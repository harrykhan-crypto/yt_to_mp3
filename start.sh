#!/bin/sh
# Start the PO token helper (localhost only) in the background, then the web app.
# yt-dlp's bgutil plugin asks http://127.0.0.1:4416 for tokens so YouTube
# is less likely to treat the server as a bot.
if [ -f /opt/pot/build/main.js ]; then
  ( cd /opt/pot
    delay=5
    while true; do
      started=$(date +%s)
      node build/main.js --host 127.0.0.1 --port 4416
      # If it ran for a while before dying, start again quickly; otherwise back off.
      if [ $(( $(date +%s) - started )) -gt 60 ]; then delay=5; fi
      echo "pot provider exited, restarting in ${delay}s" >&2
      sleep "$delay"
      delay=$(( delay * 2 )); [ "$delay" -gt 300 ] && delay=300
    done ) &
fi
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8080 \
  --proxy-headers --forwarded-allow-ips '*'
