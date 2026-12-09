FROM python:3.12-slim

WORKDIR /app

# System deps for asyncmy (MySQL C extension) and cryptography (for python-jose);
# git for the shallow clone of course repositories (RAG ingestion)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    default-libmysqlclient-dev \
    pkg-config \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000
