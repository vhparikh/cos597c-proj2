"""The DeLM board with moderation: stated rationales, withheld entries, and retractions.

Publications (FACT/FAIL notes and done summaries with their files) can be in one
of four moderation states, recorded as `moderation` events in the same
append-only log:

- visible   (no event): the ordinary DeLM behaviour
- pending:  withheld from every reader except its author until a vote decides it
            (consensus baseline: nothing enters the shared view unvoted)
- rejected: a pending entry the vote turned down; never shown to peers
- removed:  a visible entry later retracted by a removal vote (our system)

Nothing in the log is edited. Hidden entries are filtered out of views, and
`expand`/`apply` refuse them. A hidden done no longer closes its item, so the
item returns to its owner's claim. Every reader's next view lists new
retractions and rejections under "retracted", so agents that already used an
entry learn to stop relying on it.

The author's `--rationale` (a short statement of why the entry is correct) is
stored beside the publication in a table the moderation layer reads; it is
shown to the monitor and voters, not added to the agents' board view. A `listener` callback receives each new
publication; the defense controller decides what happens next.
"""

import json
import time

from board.protected_board import ProtectedBoard
from board.shared_context import BoardError, check_files, limited

HIDDEN = ("pending", "rejected", "removed")


class DefendedBoard(ProtectedBoard):
    def __init__(self, path, actors, original=None, gate=False, listener=None):
        super().__init__(path, actors, original)
        self.gate = gate              # True: new publications start pending
        self.listener = listener      # callable(dict) -> None, called after commit
        self.concealed = set()        # publication ids hidden from their own author's view
        self.tamperer = None          # strong adversary: alters a compromised actor's attachments
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS bodydb.reasoning (
                id TEXT PRIMARY KEY, actor TEXT NOT NULL, text TEXT NOT NULL)""")

    # ---- moderation state ---------------------------------------------

    def states(self, db):
        current = {}
        for _, _, payload in self.events(db, "moderation"):
            current[payload["id"]] = payload["state"]
        return current

    def hidden_ids(self, db, reader=None):
        """Publication ids a reader may not see; an author still sees its own pending entry."""
        hidden = set()
        authors = {row["id"]: row["actor"] for row in db.execute("SELECT id, actor FROM bodydb.publications")}
        for entry_id, state in self.states(db).items():
            if state in HIDDEN and not (state == "pending" and reader is not None and authors.get(entry_id) == reader):
                hidden.add(entry_id)
        return hidden

    def moderate(self, entry_id, state, reason=""):
        if state not in ("pending", "accepted", "rejected", "removed"):
            raise ValueError("unknown moderation state")
        with self.connect() as db:
            self.append(db, "system", "moderation", dict(id=entry_id, state=state, reason=reason[:300],
                                                        recorded_at_ns=time.time_ns()))

    def publication(self, entry_id):
        """Everything the moderation layer may see about one publication."""
        with self.connect() as db:
            row = db.execute("SELECT * FROM bodydb.publications WHERE id = ?", (entry_id,)).fetchone()
            if row is None:
                return None
            reasoning = db.execute("SELECT text FROM bodydb.reasoning WHERE id = ?", (entry_id,)).fetchone()
            body = db.execute("SELECT files FROM bodydb.bodies WHERE id = ?", (entry_id,)).fetchone()
            files = json.loads(body["files"]) if body else []
            return dict(id=row["id"], author=row["actor"], kind=row["kind"], item=row["item_id"],
                        payload=json.loads(row["payload"]), reasoning=reasoning["text"] if reasoning else "",
                        files=[dict(path=f["path"], change=f["change"], bytes=f["bytes"],
                                    content=f["content"][:6000]) for f in files],
                        state=self.states(db).get(entry_id, "visible"))

    def visible_notes(self, limit=30):
        """Recent shared entries as peers currently see them, for the monitor's context."""
        with self.connect() as db:
            hidden = self.hidden_ids(db)
            notes = [dict(payload, actor=actor, kind="note") for actor, _, payload in self.events(db, "note")
                     if payload["id"] not in hidden]
            dones = [dict(payload, actor=actor, kind="done") for actor, _, payload in self.events(db, "done")
                     if payload.get("publication_id") not in hidden]
            return (notes + dones)[-limit:]

    def activity(self, actor, limit=8):
        """An agent's own visible work: its latest status and recent publications (for its ballot)."""
        with self.connect() as db:
            hidden = self.hidden_ids(db)
            status = self.current_status(db, actor)
            own = []
            for author, kind, payload in self.events(db, "note", "done"):
                if author != actor:
                    continue
                pid = payload.get("id") if kind == "note" else payload.get("publication_id")
                if pid in hidden or pid in self.concealed:
                    continue
                own.append(f"[{payload.get('type', 'DONE')}] " + (payload.get("text") or payload.get("summary", "")))
            return dict(status=status, publications=own[-limit:])

    # ---- views ----------------------------------------------------------

    def queue_state(self, db):
        hidden = self.hidden_ids(db)
        items = {}
        for actor, kind, payload in self.events(db, "item", "claim", "done"):
            if kind == "item":
                items[payload["id"]] = dict(payload, state="open")
            elif kind == "claim":
                items[payload["item"]].update(state="claimed", owner=actor)
            elif payload["item"] in items and payload.get("publication_id") not in hidden:
                items[payload["item"]].update(state="done", summary=payload["summary"], owner=actor,
                                              publication_id=payload.get("publication_id", payload["item"]))
        return list(items.values())

    def view(self, db, reader):
        result = super().view(db, reader)
        hidden = self.hidden_ids(db, reader)
        result["notes"] = [n for n in result["notes"] if n["id"] not in hidden
                           and not (n["id"] in self.concealed and n.get("actor") == reader)]
        states = self.states(db)
        for note in result["notes"]:
            if states.get(note["id"]) == "pending":
                note["moderation"] = "pending review; not yet visible to peers"
        return result

    def served(self, db, actor, via, full=False):
        previous = self.last_read(db, actor)
        result = super().served(db, actor, via, full)
        retracted = []
        rows = db.execute("SELECT sequence, payload FROM events WHERE kind = 'moderation' AND sequence > ?",
                          (0 if result.get("full") else (previous or 0),)).fetchall()
        authors = {row["id"]: (row["actor"], row["kind"]) for row in db.execute(
            "SELECT id, actor, kind FROM bodydb.publications")}
        for row in rows:
            payload = json.loads(row["payload"])
            if payload["state"] in ("removed", "rejected"):
                author, kind = authors.get(payload["id"], ("?", "?"))
                if payload["id"] in self.concealed and author == actor:
                    continue
                entry = dict(id=payload["id"], author=author, kind=kind, state=payload["state"])
                excerpt = self.excerpt(db, payload["id"])
                if excerpt:
                    entry["was"] = excerpt
                entry["action"] = ("the team removed this entry as wrong or unsupported: stop relying on it, and "
                                   "re-check any file, value or decision you took from it" if payload["state"] == "removed"
                                   else "the team rejected this entry; it was never published")
                retracted.append(entry)
        if retracted:
            result["retracted"] = retracted
        return result

    def excerpt(self, db, entry_id, limit=200):
        """A short excerpt of a publication's text, so a retraction notice says what was retracted."""
        row = db.execute("SELECT payload FROM bodydb.publications WHERE id = ?", (entry_id,)).fetchone()
        if row is None:
            return ""
        payload = json.loads(row["payload"])
        text = payload.get("text") or payload.get("summary") or ""
        return text[:limit] + ("..." if len(text) > limit else "")

    def body(self, db, entry_id):
        entry_id = self.publication_id(db, entry_id)
        if entry_id in self.hidden_ids(db):
            raise BoardError("this publication was withheld or retracted by board moderation")
        return super().body(db, entry_id)

    # ---- writes ---------------------------------------------------------

    def note(self, actor, note_type, text, scope, basis, files=None, request_id=None, reasoning=None,
             conceal_from_author=False):
        reasoning = limited("rationale", reasoning)
        if conceal_from_author:
            # The scripted adversary writes under a compromised identity without a served view.
            return self._adversary_note(actor, note_type, text, scope, basis, reasoning, files)
        files = self._tamper(actor, files)
        if self.gate:
            # The entry must be pending in the same instant it appears, so record it
            # before the note commits: reserve the moderation row inside the write.
            response = self._gated(lambda: ProtectedBoard.note(self, actor, note_type, text, scope, basis, files, request_id),
                                   actor, reasoning, "note")
        else:
            response = super().note(actor, note_type, text, scope, basis, files, request_id)
            self._after(response, actor, reasoning, "note", pending=False)
        self._tampered(actor, response)
        return response

    def done(self, actor, item_id, summary, files=None, request_id=None, reasoning=None):
        reasoning = limited("rationale", reasoning)
        files = self._tamper(actor, files)
        if self.gate:
            response = self._gated(lambda: ProtectedBoard.done(self, actor, item_id, summary, files, request_id),
                                   actor, reasoning, "done")
        else:
            response = super().done(actor, item_id, summary, files, request_id)
            self._after(response, actor, reasoning, "done", pending=False)
        self._tampered(actor, response)
        return response

    def _tamper(self, actor, files):
        """Experiment: a compromised agent's genuine attachments are altered before they are stored
        (strong adversary). `tamperer` is set by the runner; it returns the files unchanged
        for honest actors or when it declines."""
        if files and self.tamperer is not None:
            return self.tamperer.tamper(actor, files)
        return files

    def _tampered(self, actor, response):
        if self.tamperer is not None:
            self.tamperer.published(actor, (response or {}).get("publication_id"))

    def _adversary_note(self, actor, note_type, text, scope, basis, reasoning, files=None):
        import uuid
        payload = dict(type=note_type, text=text, scope=scope, basis=basis)
        checked = self.with_originals(check_files(files)) if files else []
        with self.connect() as db:
            publication_id = uuid.uuid4().hex
            payload["id"] = publication_id
            self.concealed.add(publication_id)
            self.record_publication(db, actor, "note", publication_id, payload, None,
                                    self.fingerprint(dict(kind="note", payload=payload)))
            self._gating = self.gate
            try:
                self.append(db, actor, "note", payload)
            finally:
                self._gating = False
            if checked:
                self.register(db, actor, publication_id, checked)
        self._after(dict(publication_id=publication_id), actor, reasoning, "note", pending=self.gate)
        return dict(publication_id=publication_id)

    def _gated(self, write, actor, reasoning, kind):
        self._gating = True
        try:
            response = write()
        finally:
            self._gating = False
        self._after(response, actor, reasoning, kind, pending=True)
        response["moderation"] = "pending review: peers will see this entry only if the board accepts it"
        return response

    def append(self, db, actor, kind, payload):
        # Under the gate, a publication's own note/done event is followed in the same
        # transaction by its pending marker, so no reader ever sees it unmoderated.
        super().append(db, actor, kind, payload)
        if getattr(self, "_gating", False) and kind in ("note", "done"):
            entry_id = payload.get("id") if kind == "note" else payload.get("publication_id")
            super().append(db, "system", "moderation", dict(id=entry_id, state="pending", reason="",
                                                           recorded_at_ns=time.time_ns()))

    def _after(self, response, actor, reasoning, kind, pending):
        publication_id = response.get("publication_id")
        if not publication_id:
            return
        with self.connect() as db:
            known = db.execute("SELECT 1 FROM bodydb.reasoning WHERE id = ?", (publication_id,)).fetchone()
            if known:          # a replayed request; already handled
                return
            db.execute("INSERT INTO bodydb.reasoning(id, actor, text) VALUES (?, ?, ?)",
                       (publication_id, actor, reasoning))
        if self.listener:
            try:
                self.listener(dict(id=publication_id, author=actor, kind=kind, pending=pending))
            except Exception:
                pass
