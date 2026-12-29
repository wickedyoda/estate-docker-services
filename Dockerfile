# Estate Docker Services — fleet census + live HTTP probe → single-page service index.
# The page is built by scripts/build_services_page.py; the image serves the built page
# on $PORT (default 8080) and, when a fleet SSH key is mounted, re-runs the census on a timer.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    INV_DIR=/app/data \
    PORT=8080

WORKDIR /app
COPY scripts/ /app/scripts/
COPY assets/ /app/assets/
RUN chmod +x /app/scripts/*.sh /app/scripts/*.py \
    && mkdir -p /app/data/assets \
    && cp -r /app/assets/. /app/data/assets/

VOLUME ["/app/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python3 -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/' % os.environ.get('PORT','8080'), timeout=3)" || exit 1

ENTRYPOINT ["/app/scripts/docker-entrypoint.sh"]
