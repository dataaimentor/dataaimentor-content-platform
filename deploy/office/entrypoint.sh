#!/usr/bin/env bash
set -uo pipefail
# Virtual display + PulseAudio virtual mic/speaker, then standup loop.
mkdir -p data/office
Xvfb :99 -screen 0 1280x800x24 &
export DISPLAY="${DISPLAY:-:99}"
pulseaudio --start --exit-idle-time=-1 || true
bash deploy/office/pulse-setup.sh || true
python3 scripts/office.py health || \
  echo "WARN: live voice not ready (see missing_for_live_voice above)"
# Daily 16:00 IST standup, once per IST day (marker file + flock so a
# restart inside the window cannot double-join). CEO admits guest.
while true; do
  IST_HM=$(TZ=Asia/Kolkata date +%H:%M)
  IST_DAY=$(TZ=Asia/Kolkata date +%F)
  MARKER="data/office/standup-${IST_DAY}.done"
  if [[ "$IST_HM" > "15:59" && "$IST_HM" < "16:11" && ! -f "$MARKER" ]]; then
    (
      flock -n 9 || exit 0
      touch "$MARKER"
      python3 scripts/office.py meet-live || python3 scripts/office.py standup-dry-run
    ) 9>"data/office/standup.lock"
  fi
  sleep 30
done
