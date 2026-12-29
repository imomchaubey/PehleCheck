FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 PEHLECHECK_DB=/data/pehlecheck.db PATH=/app/.venv/bin:$PATH
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev
COPY app ./app
# The image ships no list data. The link makes ingestion's data/raw/ land in the volume.
RUN useradd --create-home --uid 10001 app && mkdir /data && chown app /data && ln -s /data /app/data
USER app
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
