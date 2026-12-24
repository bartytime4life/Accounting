FROM python:3.13-slim
# Unfinished forms are kept in the home folder. The disk is read-only outside the volumes, so home is the data volume.
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 HOME=/data LEDGER_HOST=0.0.0.0 LEDGER_DATA=/data LEDGER_BACKUPS=/backups
# DejaVu covers more languages in PDFs than the font that comes with ReportLab.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --no-create-home ledger && install -d -o ledger -g ledger -m 700 /data /backups
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src src
USER ledger
EXPOSE 8766
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8766/healthz', timeout=4)"]
CMD ["python", "src/online.py"]
