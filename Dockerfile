# Images are named in FROM lines so Dependabot can find and update them. Docker Official Images come from
# AWS's mirror rather than Docker Hub, whose pulls fail on GitHub's runners.
# Images are named in FROM lines so Dependabot can find and update them.
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM public.ecr.aws/docker/library/python:3.15-slim
LABEL authors="Jonathan Castellani"


COPY --from=uv /uv /uvx /bin/

ENV VIRTUAL_ENV=/app/.venv
ENV PATH="/app/.venv/bin:${PATH}"

USER root
# uv installs the app's dependencies, so the base image's pip is never used. Removing it also removes the
# packages it vendors, which scanners flag (e.g. setuptools for CVE-2025-47273).
RUN apt-get update && \
    apt-get -y upgrade && \
    python -m pip uninstall --yes --root-user-action=ignore pip && \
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
