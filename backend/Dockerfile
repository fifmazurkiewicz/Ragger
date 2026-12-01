FROM python:3.12.14-slim
WORKDIR /app
ENV HF_HOME=/data/huggingface
RUN pip install --no-cache-dir uv==0.12.17
COPY packages/ragger-docling /packages/ragger-docling
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --group ingest
COPY backend/src ./src
COPY prompts /prompts
COPY bench /bench
RUN cd /bench && uv sync --frozen --no-dev
RUN uv sync --frozen --no-dev --group ingest
ENV RAGGER_BENCH_ROOT=/bench
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "ragger.main:app", "--host", "0.0.0.0", "--port", "8000"]