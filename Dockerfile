# GlossDesk Web Demo image. Build from the glossdesk project root:
#   docker build -t glossdesk-web -f Dockerfile .
#   docker run -p 8000:8000 -e GLOSSDESK_MAAS_ENDPOINT=... -e GLOSSDESK_MAAS_API_KEY=... glossdesk-web
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# opencv runtime deps
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY webapp/requirements-web.txt ./requirements-web.txt
RUN pip install -r requirements-web.txt

COPY glossdesk ./glossdesk
COPY webapp ./webapp

ENV GLOSSDESK_WEB_BACKEND=mymemory PORT=8000
EXPOSE 8000

CMD ["python", "-m", "flask", "--app", "webapp.app", "run", "--host", "0.0.0.0", "--port", "8000"]
