#!/usr/bin/env bash
# Remove the login name and host names from files copied back from the shared workstation
# (top/uptime snapshots list user names). Name list from $WS_SCRUB (not stored here).
set -euo pipefail
cd "$(dirname "$0")/.."
: "${WS_SCRUB:?space-separated names to remove}"
for n in $WS_SCRUB; do
  grep -rlF "$n" results/workstation results/env/workstation 2>/dev/null | xargs -r sed -i "s/$n/anon/g" || true
done
grep -rlE "csie|ws[0-9]+\." results/workstation results/env/workstation 2>/dev/null \
  | xargs -r sed -i -E 's/[a-z0-9.-]*csie[a-z0-9.-]*/HOST/g; s/\bws[0-9]+\b/HOST/g' || true
left=$(for n in $WS_SCRUB; do grep -rlF "$n" results/workstation results/env/workstation; done 2>/dev/null | wc -l || true)
echo "scrubbed; files still matching: $left"
