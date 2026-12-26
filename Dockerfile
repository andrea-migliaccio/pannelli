FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DB_PATH=/data/pannelli.db
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . \
 && useradd -r -u 10001 pannelli && mkdir /data && chown pannelli /data
USER pannelli
VOLUME /data
CMD ["python", "-m", "pannelli"]
