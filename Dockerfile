# PO token helper for YouTube (prebuilt Node server from the upstream project)
FROM brainicism/bgutil-ytdlp-pot-provider:2.0.2-node AS pot
FROM denoland/deno:bin-2.9.8 AS deno

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DATA_DIR=/tmp/tunegrab
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
 && rm -rf /var/lib/apt/lists/*
# yt-dlp needs a JavaScript runtime (deno) to read YouTube pages
COPY --from=deno /deno /usr/local/bin/deno
# Node runtime + token server
COPY --from=pot /usr/local/bin/node /usr/local/bin/node
COPY --from=pot /app /opt/pot
WORKDIR /srv
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY app ./app
COPY start.sh ./start.sh
RUN useradd --create-home --uid 1000 tunegrab
USER tunegrab
EXPOSE 8080
CMD ["./start.sh"]
