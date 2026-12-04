# Stage 1: Build Java 21 Spring Boot JAR
FROM maven:3.9.9-eclipse-temurin-21 AS java-builder
WORKDIR /build
COPY backend-springboot/pom.xml ./pom.xml
RUN mvn dependency:go-offline -B
COPY backend-springboot/src ./src
RUN mvn clean package -DskipTests -B

# Stage 2: Combined Java 21 + Python 3.12 + Tesseract OCR runtime for Render
FROM eclipse-temurin:21-jre-noble
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    tesseract-ocr \
    tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# Create Python virtual environment for rag-python
RUN python3 -m venv /opt/venv
COPY rag-python/requirements.txt /app/rag-python/requirements.txt
RUN /opt/venv/bin/pip install --no-cache-dir -r /app/rag-python/requirements.txt

COPY rag-python/app /app/rag-python/app
COPY data/sample_pdfs /app/data/sample_pdfs
COPY --from=java-builder /build/target/*.jar /app/app.jar
COPY start-backend.sh /app/start-backend.sh
RUN sed -i 's/\r$//' /app/start-backend.sh && chmod +x /app/start-backend.sh

ENV PYTHONUNBUFFERED=1
ENV APP_DB_PATH=/app/data/app.db
ENV RAG_DB_PATH=/app/data/rag_index.db
ENV UPLOAD_DIR=/app/data/uploads
ENV SAMPLE_PDF_DIR=/app/data/sample_pdfs
ENV RAG_SERVICE_URL=http://127.0.0.1:8000
ENV AUTO_SEED=true
ENV PORT=8080

EXPOSE 8080
CMD ["/app/start-backend.sh"]
