ARG PYTHON_BASE_IMAGE="python:3.15-slim"

FROM ${PYTHON_BASE_IMAGE}
LABEL authors="Jonathan Castellani"


COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

ENV VIRTUAL_ENV=/app/.venv
ENV PATH="/app/.venv/bin:${PATH}"

USER root
RUN apt-get update && \
    apt-get -y upgrade && \
    adduser --uid 1000 --disabled-password --comment "Rest API runtime user" api && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
RUN chown -R api:api /app
USER api
COPY --chown=api:api --chmod=0744 pyproject.toml uv.lock alembic.ini ./
COPY --chown=api:api --chmod=0744 ./src/ ./src/
RUN uv sync --frozen --no-cache --no-dev

EXPOSE 8000

ENTRYPOINT ["uvicorn", "basic_rest_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
# ENTRYPOINT ["bash"]
