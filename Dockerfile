FROM python:3.13-slim
WORKDIR /srv
COPY pyproject.toml alembic.ini ./
COPY app ./app
COPY alembic ./alembic
RUN pip install --no-cache-dir -e . && useradd --system pos
USER pos
CMD ["python", "-m", "app", "worker"]
