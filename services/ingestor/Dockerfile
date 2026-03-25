FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
ENV TZ=America/Chicago
WORKDIR /app
COPY services/ingestor/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/ingestor/app ./app
COPY services/shared ./services/shared
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
