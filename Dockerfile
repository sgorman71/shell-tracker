FROM python:3.15-slim

WORKDIR /app

COPY LICENSE.md /app/
COPY server.py /app/server.py
COPY backup.py /app/backup.py
COPY dist /app/dist

RUN mkdir -p /app/data

EXPOSE 8080

CMD ["python", "server.py"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD ["python", "-c", "import json,urllib.request; assert json.load(urllib.request.urlopen('http://127.0.0.1:8080/healthz',timeout=3))['schema_version']==14"]
