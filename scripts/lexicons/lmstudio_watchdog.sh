#!/bin/bash
# Reload the model in LM Studio when a lexicon run stops making progress. See README.md.
# usage: scripts/lexicons/lmstudio_watchdog.sh <lang>      (run next to run_lexicon.sh, e.g. with nohup)
#
# LM Studio sometimes stops answering while it still shows the model as GENERATING: every request
# times out, and ejecting the model fixes it. Every CHECK seconds this script looks at the newest
# file in out-<lang>/{ugl,uhl}/content; if nothing was written for STALL seconds while
# translate_lexicon.py is running, it unloads the model. The next request loads it again
# (just-in-time loading must be on in LM Studio). It exits when translate_lexicon.py has stopped.
set -u
lang=${1:?usage: lmstudio_watchdog.sh <lang>}
dir=$(cd "$(dirname "$0")" && pwd)
work=${LEXICON_WORK:-$dir/../../temp/es-419_lexicons}
out=$work/out-$lang; [ "$lang" = es-419 ] && out=$work/out
model=${LEX_MODEL:-qwen/qwen3.8-27b}
lms=${LMS:-$(command -v lms || echo "$HOME/.cache/lm-studio/bin/lms")}
CHECK=${CHECK:-300}   # seconds between checks
STALL=${STALL:-1200}  # seconds without a new entry that count as a stall (a batch normally takes 1-3 min)

log() { echo "$(date '+%F %T') watchdog $lang: $*"; }

newest() {  # modification time of the newest entry, in seconds since 1970
  find "$out"/ugl/content "$out"/uhl/content -name '*.json' -print0 2>/dev/null | xargs -0 stat -f %m 2>/dev/null | sort -n | tail -1
}

log "started (model $model, check every ${CHECK}s, stall after ${STALL}s)"
last_reload=0
while sleep "$CHECK"; do
  pgrep -f "translate_lexicon.py --lang $lang " >/dev/null || { log "translate_lexicon.py not running; exiting"; exit 0; }
  now=$(date +%s); t=$(newest); t=${t:-$now}
  idle=$((now - t))
  [ "$idle" -lt "$STALL" ] && continue
  # don't reload again while the model is still loading or the run is catching up
  [ $((now - last_reload)) -lt "$STALL" ] && continue
  log "no new entry for ${idle}s; unloading $model"
  "$lms" unload "$model" 2>&1 | sed 's/^/  lms: /'
  last_reload=$now
  # one small request loads the model again
  if curl -s -m 600 localhost:1234/v1/chat/completions -H 'Content-Type: application/json' \
      -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"Say OK\"}],\"max_tokens\":5,\"reasoning_effort\":\"none\"}" |
      grep -q '"choices"'; then
    log "model answers again"
  else
    log "model still not answering after reload"
  fi
done
