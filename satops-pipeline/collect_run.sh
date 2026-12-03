#!/usr/bin/env bash
# Copy the evidence of an unattended run into the repository, then run review_run.py on it.
# Read-only on the service folder. Never copies .cs16 files.
#
# Usage (after the run window has ended):
#   bash collect_run.sh <service_base_dir> <start_utc> <end_utc> <out_dir> [expected_code_version] [pass_list.json]
# Example for run 1:
#   bash collect_run.sh ~/dev/satops-internship/satops-pipeline \
#        2026-11-19T17:08:06Z 2026-11-21T17:08:06Z evidence/unattended_run_1 \
#        7074435c03883aad68f44f4ef0bd1060034ce63b evidence/unattended_run_1/expected_passes.json
set -u
BASE="${1:?service base dir}"; START="${2:?start UTC}"; END="${3:?end UTC}"; OUT="${4:?output dir}"
VER="${5:-}"; PLIST="${6:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$OUT/sidecars" "$OUT/decode_logs"

{
  echo "collected_at_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "service_base_dir: $BASE"
  echo "run_window_utc: $START .. $END"
  echo "service_checkout_head: $(git -C "$BASE" rev-parse HEAD 2>&1)"
  echo "service_checkout_status:"; git -C "$BASE" status --short --untracked-files=no 2>&1 | sed 's/^/  /'
  echo; echo "== systemctl show"
  systemctl show satops-pipeline -p ActiveState -p ActiveEnterTimestamp -p ExecMainStartTimestamp -p NRestarts 2>&1
  echo; echo "== df -h $BASE"; df -h "$BASE" 2>&1
} > "$OUT/RUN_END.txt"

journalctl -u satops-pipeline --since "$(date -d "$START" '+%Y-%m-%d %H:%M:%S')" \
           --until "$(date -d "$END" '+%Y-%m-%d %H:%M:%S')" --no-pager -o short-iso-precise \
           > "$OUT/journal.txt" 2>&1

cp "$BASE/catalogue.jsonl" "$OUT/catalogue.jsonl" 2>/dev/null || echo "no catalogue.jsonl" > "$OUT/catalogue.MISSING"
cp "$BASE"/logs/pipeline.log* "$OUT/" 2>/dev/null
cp "$BASE/state/schedule.json" "$OUT/schedule_at_end.json" 2>/dev/null
for sc in "$BASE"/passes/*/sidecar.json; do
  [ -f "$sc" ] || continue
  pid="$(basename "$(dirname "$sc")")"
  cp "$sc" "$OUT/sidecars/$pid.json"
  [ -f "$(dirname "$sc")/decode.log" ] && cp "$(dirname "$sc")/decode.log" "$OUT/decode_logs/$pid.log"
done
# Listing only (sizes), so file presence can be checked without copying recordings.
( cd "$BASE" && find passes state -maxdepth 2 -type f -printf '%TY-%Tm-%TdT%TH:%TM %10s %p\n' | sort ) > "$OUT/file_listing.txt"

ARGS=(--base-dir "$BASE" --start "$START" --end "$END" --now-utc "$(date -u +%Y-%m-%dT%H:%M:%SZ)")
[ -n "$VER" ] && ARGS+=(--expected-code-version "$VER")
[ -n "$PLIST" ] && ARGS+=(--pass-list "$PLIST")
python3 "$HERE/review_run.py" "${ARGS[@]}" > "$OUT/review_run_output.txt" 2>&1
echo "review_run.py exit code: $?" >> "$OUT/review_run_output.txt"

find "$OUT" -name '*.cs16' -print -delete
echo "Collected into $OUT:"; ls -la "$OUT"
echo; cat "$OUT/review_run_output.txt"
