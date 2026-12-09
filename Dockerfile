FROM python:3.13-slim
WORKDIR /srv/scholytics
COPY requirements.txt constraints-runtime.txt scholytics.py ./
RUN PIP_NO_CACHE_DIR=1 python scholytics.py --system-python setup --runtime-only && useradd --create-home --uid 10001 scholytics
COPY app app
COPY web web
COPY theme theme
COPY scripts scripts
COPY data/sources.json data/sources.json
COPY data/clean-data/demo data/clean-data/demo
COPY data/analytics-data/school_evidence.json data/analytics-data/validation_report.json data/analytics-data/eda_report.json data/analytics-data/release_manifest.json data/analytics-data/related_catalog.json data/analytics-data/unmapped_catalog.json data/analytics-data/
RUN mkdir -p /srv/scholytics/data/row-data /var/lib/scholytics/row-data && chown -R scholytics:scholytics /srv/scholytics/data /var/lib/scholytics
USER scholytics
ENV SCHOLYTICS_MODE=evidence SCHOLYTICS_DB=/var/lib/scholytics/live.sqlite3 SCHOLYTICS_RAW_DIR=/var/lib/scholytics/row-data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2)"
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log"]
