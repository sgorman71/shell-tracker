FROM python:3.12-slim

WORKDIR /app

COPY server.py /app/server.py
COPY backup.py /app/backup.py
COPY dist /app/dist
COPY migration-backup.json /app/migration-backup.json

RUN mkdir -p /app/data

EXPOSE 8080

CMD ["python", "server.py"]
