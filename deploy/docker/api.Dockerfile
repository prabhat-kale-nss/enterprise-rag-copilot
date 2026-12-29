# Build from the project root: docker build -f deploy/docker/api.Dockerfile -t northwind/copilot-api:local .
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 STATE_DIR=/state EMBEDDING_CACHE=/app/embeddings
WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt \
    && useradd --uid 10001 --no-create-home copilot && mkdir /state && chown 10001 /state
COPY backend ./backend
COPY data ./data
# The embedding model is part of the image, so a pod needs no internet access to start.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='/app/embeddings')" \
    && chmod -R a+rX /app
USER 10001
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]