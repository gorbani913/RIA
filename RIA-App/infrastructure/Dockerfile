FROM python:3.13-slim@sha256:e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /service
COPY backend/pyproject.toml backend/requirements.lock ./
COPY backend/src ./src
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps . && useradd --uid 10002 --create-home ria
USER 10002
EXPOSE 8102
CMD ["uvicorn", "ria_app.main:app", "--host", "0.0.0.0", "--port", "8102"]

FROM base AS test
USER root
RUN pip install --no-cache-dir '.[dev]'
COPY backend/tests ./tests
USER 10002
CMD ["pytest", "-q", "-p", "no:cacheprovider"]
