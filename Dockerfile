ARG BUILD_BASE=python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
FROM ${BUILD_BASE} AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN groupadd --gid 10001 equity && useradd --uid 10001 --gid equity --create-home equity
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/uv.lock /app/pyproject.toml /app/
COPY migrations ./migrations
COPY alembic.ini ./
COPY docs/reports/research-v2-results.json ./docs/reports/research-v2-results.json
ENV PATH="/app/.venv/bin:$PATH" POLARS_MAX_THREADS=2 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2
RUN mkdir -p /app/Data /app/var && chown -R equity:equity /app
USER equity
EXPOSE 8000
CMD ["uvicorn", "equity.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
