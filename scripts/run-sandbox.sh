#!/usr/bin/env bash
set -euo pipefail

IMAGE="${IMAGE:-sandbox-agent:day2}"
CPUS="${CPUS:-1}"
MEMORY="${MEMORY:-256M}"

exec container run \
  --rm \
  --cap-drop=ALL \
  --cpus "$CPUS" \
  --memory "$MEMORY" \
  --read-only \
  --tmpfs /tmp \
  --network none \
  --no-dns \
  "$IMAGE" \
  "$@"
