#!/usr/bin/env bash
set -e

mkdir -p /app/data/uploads

# Start Python LangGraph RAG service internally on port 8000
cd /app/rag-python
/opt/venv/bin/uvicorn app.api.main:app --host 127.0.0.1 --port 8000 &
RAG_PID=$!

# Start Java 21 Spring Boot gateway on Render's $PORT (or 8080)
cd /app
exec java -Xmx240m -XX:+UseSerialGC -jar /app/app.jar --server.port="${PORT:-8080}"
