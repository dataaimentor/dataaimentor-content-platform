#!/usr/bin/env bash
set -euo pipefail
# Virtual display + PulseAudio virtual mic/speaker, then standup loop.
Xvfb :99 -screen 0 1280x800x24 &
pulseaudio --start --exit-idle-time=-1 || true
bash deploy/office/pulse-setup.sh || true
python3 scripts/office.py health || true
# Daily 16:00 IST standup: host loop checks IST time, joins Meet live.
# CEO must admit guest if prompted. Ctrl-C / systemd stop ends service.
while true; do
  IST_HM=$(TZ=Asia/Kolkata date +%H:%M)
  if [ "$IST_HM" = "16:00" ]; then
    python3 scripts/office.py meet-live || python3 scripts/office.py standup-dry-run
    sleep 1800
  fi
  sleep 30
done
