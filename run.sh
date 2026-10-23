#!/usr/bin/env bash
# Build the image and run the container.
# Configuration is read from .env.
set -euo pipefail
cd "$(dirname "$0")"

[[ -f .env ]] || { echo "Missing .env - copy .env.example to .env and edit it."; exit 1; }

IMAGE="${IMAGE:-usd-cop-tracker}"
CONTAINER="${CONTAINER:-usd-cop-tracker}"
DATA_DIR="$(cygpath -m . 2>/dev/null || wslpath -m . 2>/dev/null || pwd)/data"

docker build -t "$IMAGE" .

docker rm -f "$CONTAINER" >/dev/null 2>&1 || true

docker run -d \
  --name "$CONTAINER" \
  --restart unless-stopped \
  --log-driver json-file \
  --log-opt max-size=5m \
  --log-opt max-file=10 \
  -v "$DATA_DIR:/app/data" \
  --env-file .env \
  "$IMAGE"

echo "Started $CONTAINER. Logs: docker logs -f $CONTAINER"
