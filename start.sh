#!/bin/sh
# Start the PO token helper (localhost only) in the background, then the web app.
# yt-dlp's bgutil plugin asks http://127.0.0.1:4416 for tokens so YouTube
# is less likely to treat the server as a bot.
if [ -f /opt/pot/build/main.js ]; then
  ( cd /opt/pot && while true; do
      node build/main.js --host 127.0.0.1 --port 4416
      echo "pot provider exited, restarting in 5s" >&2
      sleep 5
    done ) &
fi
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8080 \
  --proxy-headers --forwarded-allow-ips '*'
