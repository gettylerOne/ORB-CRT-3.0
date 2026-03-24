FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev tzdata && rm -rf /var/lib/apt/lists/*
ENV TZ=America/Chicago
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["alembic", "upgrade", "head"]
