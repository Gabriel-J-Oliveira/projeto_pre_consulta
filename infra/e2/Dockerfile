FROM python:3.14.4-slim-trixie@sha256:2ca02f32b4d9d893863367ce07ec1972819f476dd38d8612f2a9cb6a41cbb727

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils tesseract-ocr tesseract-ocr-por fonts-dejavu-core util-linux \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
COPY infra/e2/requirements.txt /tmp/requirements-e2.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/requirements-e2.txt \
    && python -m pip check \
    && groupadd --gid 10001 preconsulta \
    && useradd --uid 10001 --gid preconsulta --create-home preconsulta \
    && install -d -m 0700 -o preconsulta -g preconsulta /var/lib/preconsulta/documents
COPY . /app/
USER preconsulta
