FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY services/layer3-storage-ml-analytics/xai/requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements.txt

COPY services/layer3-storage-ml-analytics/xai /app/services/layer3-storage-ml-analytics/xai

ENV PYTHONPATH=/app/services/layer3-storage-ml-analytics/xai

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8086"]
