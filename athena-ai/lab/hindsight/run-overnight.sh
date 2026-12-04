#!/usr/bin/env bash
# Tonight's memory trial, as the hslab user on the NUC. Started by hand with:
#   sudo -u hslab -H setsid nohup bash ~/hs/lab/run-overnight.sh 2026-12-02T23:00Z 2026-12-03T04:00Z > ~/hs/overnight.out 2>&1 &
# It waits until START (UTC), runs Hindsight, the Markdown memory and the whole-history
# control until DEADLINE (UTC), then stops Hindsight and puts Athena's NUC brain back exactly as
# athena-preload.service loads it. 23:00Z-04:00Z is 01:00-06:00 in South Africa.
set -u
START=$1
DEADLINE=$2
ONLY=${3:-hindsight,wiki,full}
cd ~/hs

now=$(date -u +%s); start=$(date -u -d "${START/Z/ UTC}" +%s)
[ "$start" -gt "$now" ] && sleep $((start - now))
echo "started $(date -u +%FT%TZ)"

# Hindsight with its models offline (they were fetched once on 2 Dec).
if [ -f server.pid ] && kill -0 "$(cat server.pid)" 2>/dev/null; then kill "$(cat server.pid)"; sleep 5; fi
bash ./start.sh || { echo "Hindsight didn't start"; }

# Every outside connection made by this user, every 3 s, for the report.
(while :; do ss -tnpe state established 2>/dev/null | grep "uid:$(id -u)" | grep -vE "127\.0\.0\.1|\[::1\]|::ffff:127"; sleep 3; done) >> overnight_conns.txt &
MON=$!

.venv/bin/python lab/trial.py --deadline "$DEADLINE" --only "$ONLY"

kill $MON 2>/dev/null
[ -f server.pid ] && kill "$(cat server.pid)" 2>/dev/null
# trial.py writes to lab/results (next to itself)
.venv/bin/python lab/score.py lab/results > lab/results/score.md
echo "outside connections by hslab: $(sort -u overnight_conns.txt | wc -l)" >> lab/results/score.md

# Put Athena's NUC brain back as she loads it (same as athena-preload.service).
curl -s -o /dev/null -w "brain reload %{http_code}\n" http://127.0.0.1:11434/api/generate \
  -d '{"model":"qwen3.5:35b-a3b","keep_alive":-1,"options":{"num_ctx":16384,"num_thread":10,"num_batch":128}}'
echo "finished $(date -u +%FT%TZ)"
