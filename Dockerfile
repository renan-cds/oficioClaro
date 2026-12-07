# Ofício Claro — imagem produção (Fly.io gru)
FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    OFICIO_CLARO_AUTO_LLM=0

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-embeddings.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir -r requirements-embeddings.txt \
    && rm -rf /root/.cache/pip

COPY backend backend
COPY frontend frontend
COPY scripts scripts
COPY schemas schemas
COPY tests tests
COPY data/sources.json data/sources.json
COPY docs/design docs/design

# Índice demo embutido em /app/data (copiado para volume no entrypoint)
RUN OFICIO_DATA_DIR=/app/data python scripts/run_pipeline.py --use-fixtures --skip-discovery --demo-static-export
ENV OFICIO_DATA_DIR=/data

COPY deploy/fly/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8080
ENTRYPOINT ["/entrypoint.sh"]