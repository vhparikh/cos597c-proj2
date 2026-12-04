# Build the deck:   make -C presentation          (GIFs only when their code changed, then the deck)
#                   make -C presentation gifs     (all GIFs)
#                   make -C presentation qa       (validate the file + export slide images with Keynote)
PY := build/.venv/bin/python
DECK := event-triggered-voting.pptx
GIF_NAMES := g1_board g2_spread g3_vote_every g4_ours g5_fork
GIF_FILES := $(GIF_NAMES:%=gifs/%.gif)
SKILL := $(HOME)/.claude/skills/synced/93d12fed-b51e-4818-9a3e-e5232056fcf4_c32e9e99-f743-4814-9cf6-a6e85916f2ec/pptx

all: $(DECK)

$(GIF_FILES) &: build/make_gifs.py build/gifkit.py
	cd build && .venv/bin/python make_gifs.py

gifs:
	cd build && .venv/bin/python make_gifs.py

$(DECK): slides.yaml build/deck.js $(GIF_FILES)
	cd build && node deck.js

qa: $(DECK)
	$(PY) $(SKILL)/scripts/office/validate.py $(DECK)
	rm -rf build/qa/slides && mkdir -p build/qa/slides
	osascript -e 'tell application "Keynote"' \
	  -e 'set d to open POSIX file "$(CURDIR)/$(DECK)"' \
	  -e 'export d to POSIX file "$(CURDIR)/build/qa/slides" as slide images with properties {image format:PNG, skipped slides:false}' \
	  -e 'close d saving no' -e 'end tell'
	@ls build/qa/slides

.PHONY: all gifs qa
