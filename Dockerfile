FROM node:24-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir uv && useradd -m app
COPY pyproject.toml uv.lock ./
COPY evidrant/ evidrant/
RUN uv sync --frozen --no-dev
COPY --from=web /web/dist web/dist
COPY recordings/ recordings/
COPY data/taxi/ data/taxi/
RUN mkdir -p var && chown app var
USER app
ENV PATH="/app/.venv/bin:$PATH" PORT=8000
# One process on purpose: run limits and the spending cap are kept per process.
CMD ["sh", "-c", "exec uvicorn evidrant.api:create_app --factory --host 0.0.0.0 --port $PORT"]
