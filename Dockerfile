FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
WORKDIR /srv/coffee
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app app
COPY alembic.ini .
ENV PATH="/srv/coffee/.venv/bin:${PATH}" APP_HOST=0.0.0.0
CMD ["python", "-m", "app"]
