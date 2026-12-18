FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY triageops ./triageops
COPY data ./data
COPY scripts ./scripts
# train at build time so the container starts fast and never trains on a request
RUN python scripts/train.py

EXPOSE 8050
CMD ["uvicorn", "triageops.main:app", "--host", "0.0.0.0", "--port", "8050"]
