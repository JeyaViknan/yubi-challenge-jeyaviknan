#!/usr/bin/env bash
# Build the image, run the full pipeline on the sample data and verify the audit log,
# timing the whole thing.
# Fails if the total exceeds the 180 s budget.
# Usage: scripts/time_run.sh [INPUT_DIR]
set -euo pipefail

IMAGE="${IMAGE:-voxassure:local}"
BUDGET_S="${BUDGET_S:-180}"
INPUT_DIR="${1:-}"

start=$(date +%s)

echo "== docker build ($IMAGE)"
docker build --quiet --tag "$IMAGE" .

mkdir -p out
run_args=(--rm --network none --user "$(id -u):$(id -g)" -v "$PWD/out:/app/out")
if [ -n "$INPUT_DIR" ]; then
  abs_input="$(cd "$INPUT_DIR" && pwd)"
  run_args+=(-v "$abs_input:/input:ro")
  cmd=(run --input /input --out out)
else
  cmd=(run --input data/sample --out out)
fi

echo "== docker run (no network)"
docker run "${run_args[@]}" "$IMAGE" "${cmd[@]}"

echo "== verify the audit log's hash chain"
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD/out:/app/out" \
  "$IMAGE" verify-log --log out/audit_log.jsonl

end=$(date +%s)
elapsed=$((end - start))
echo "== total wall clock: ${elapsed}s (budget ${BUDGET_S}s)"
if [ "$elapsed" -gt "$BUDGET_S" ]; then
  echo "FAIL: exceeded the ${BUDGET_S}s budget" >&2
  exit 1
fi
