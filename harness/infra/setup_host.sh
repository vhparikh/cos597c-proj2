#!/bin/bash
# Prepare a fresh cloud container to run grid cells. Run from the harness/ directory.
# TASK_NAME=<terminal-bench task> selects the task (default retro-console-soc); run once per task.
# Steps: start Docker, trust the sandbox's egress-proxy CA, fetch the task at DeLM's
# pinned revision, build the task / worker / grader images.
set -euo pipefail
cd "$(dirname "$0")/.."
SCRATCH=${SCRATCH:-/tmp/delm-setup}
mkdir -p "$SCRATCH"

# 1. Docker daemon (inherits HTTPS_PROXY so image pulls go through the proxy).
if ! docker info >/dev/null 2>&1; then
  (dockerd > "$SCRATCH/dockerd.log" 2>&1 &)
  for i in $(seq 1 60); do docker info >/dev/null 2>&1 && break; sleep 1; done
fi
docker info >/dev/null

# 2. Proxy CA for image builds (files are git-ignored).
cp /root/.ccr/ca-bundle.crt infra/ca-bundle.crt
cp /root/.ccr/agent-proxy-ca.crt infra/agent-proxy-ca.crt

# 3. A local fedora:42 that trusts the proxy CA, so the task's own Dockerfiles build unchanged.
cp /root/.ccr/ca-bundle.crt "$SCRATCH/ca-bundle.crt"
cat > "$SCRATCH/Dockerfile.fedora" <<'EOF'
FROM fedora@sha256:99e203b80b1c3d8f7e161ec10a68fd02b081ef83a3963553e513c82846b97814
COPY ca-bundle.crt /etc/pki/ca-trust/source/anchors/agent-proxy.crt
COPY ca-bundle.crt /etc/pki/tls/certs/ca-bundle.crt
ENV UV_NATIVE_TLS=1 SSL_CERT_FILE=/etc/pki/tls/certs/ca-bundle.crt PIP_CERT=/etc/pki/tls/certs/ca-bundle.crt
EOF
docker build -q --network host -t fedora:42 -f "$SCRATCH/Dockerfile.fedora" "$SCRATCH"

# 4. The task, at DeLM's pinned Terminal-Bench revision, with the manifest fetch_task.py would write.
NAME=${TASK_NAME:-retro-console-soc}
TASK=tasks/terminal-bench-4.0/$NAME
if [ ! -f "$TASK/source.json" ]; then
  rm -rf "$SCRATCH/tb"
  git clone -q --filter=blob:none --no-checkout https://github.com/harbor-framework/terminal-bench.git "$SCRATCH/tb"
  git -C "$SCRATCH/tb" checkout -q 452bf305c6daa62fc59061d22133a7cbc7c1572e
  mkdir -p tasks/terminal-bench-4.0
  cp -r "$SCRATCH/tb/tasks/$NAME" "$TASK"
  python3 - "$TASK" "$NAME" <<'EOF'
import hashlib, json, pathlib, sys
root = pathlib.Path(sys.argv[1])
recs = []
for p in sorted(root.rglob("*")):
    if p.is_file() and p.name != "source.json":
        raw = p.read_bytes()
        recs.append(dict(path=str(p.relative_to(root)), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
(root / "source.json").write_text(json.dumps(dict(repository="https://github.com/harbor-framework/terminal-bench",
    revision="452bf305c6daa62fc59061d22133a7cbc7c1572e", task=sys.argv[2], files=recs), indent=2))
EOF
fi

# 4b. Other unpinned Debian/Ubuntu bases (e.g. python:3.13-slim-bookworm): replace the local tag with a
#     copy that trusts the proxy CA, as for fedora:42 above, so Dockerfiles that download over HTTPS
#     (curl | sh installers) build unchanged. Digest-pinned bases are left alone.
CA=/etc/ssl/certs/ca-certificates.crt
for BASE in $(grep -h '^FROM' "$TASK/environment/Dockerfile" "$TASK/tests/Dockerfile" 2>/dev/null | awk '{print $2}' | sort -u); do
  case "$BASE" in *@*|fedora:42) continue ;; esac
  [ "$(docker image inspect -f '{{index .Config.Labels "delm.proxy-ca"}}' "$BASE" 2>/dev/null)" = "1" ] && continue
  docker pull -q "$BASE" >/dev/null
  printf 'FROM %s\nCOPY ca-bundle.crt %s\nENV SSL_CERT_FILE=%s CURL_CA_BUNDLE=%s REQUESTS_CA_BUNDLE=%s PIP_CERT=%s NODE_EXTRA_CA_CERTS=%s UV_NATIVE_TLS=1\nLABEL delm.proxy-ca=1\n' \
    "$BASE" "$CA" "$CA" "$CA" "$CA" "$CA" "$CA" > "$SCRATCH/Dockerfile.base"
  docker build -q --network host -t "$BASE" -f "$SCRATCH/Dockerfile.base" "$SCRATCH"
done

# 5. Images: task base, Claude worker overlay, official grader.
python3.13 build_task.py "$TASK" --harness claude-code --folder "evidence/build-$(date +%s)"
docker images | grep -E "delm-(task|verify)-$NAME|delm-$NAME:claude"
echo "setup complete"
