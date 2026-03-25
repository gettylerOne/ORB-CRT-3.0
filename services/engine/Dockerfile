FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
ENV TZ=America/Chicago
WORKDIR /app
COPY services/engine/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/engine/app ./app
COPY services/shared ./services/shared
COPY gsd_handoff/legacy ./gsd_handoff/legacy
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
