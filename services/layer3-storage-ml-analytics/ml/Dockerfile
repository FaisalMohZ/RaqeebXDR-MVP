FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY services/layer3-storage-ml-analytics/ml/requirements.service.txt /tmp/requirements.service.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements.service.txt

COPY services/layer3-storage-ml-analytics/ml /app/services/layer3-storage-ml-analytics/ml

ENV PYTHONPATH=/app/services/layer3-storage-ml-analytics/ml

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8087"]
