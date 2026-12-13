FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pyyaml==6.0.2 websocket-client==1.8.0 smbprotocol==1.15.0 \
 && git config --system --add safe.directory '*'
WORKDIR /app
COPY backup.py /app/backup.py
ENV TZ=Europe/Amsterdam
ENTRYPOINT ["python", "-u", "/app/backup.py"]
