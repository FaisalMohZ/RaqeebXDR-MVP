FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY run_policy_response.py .
COPY automation ./automation

ENTRYPOINT ["python", "/app/run_policy_response.py"]
