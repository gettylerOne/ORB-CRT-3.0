FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev tzdata && rm -rf /var/lib/apt/lists/*
ENV TZ=America/Chicago
WORKDIR /app
COPY services/migrations/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/migrations/alembic.ini ./alembic.ini
COPY services/migrations/alembic ./alembic
COPY services/shared ./services/shared
CMD ["alembic", "upgrade", "head"]
