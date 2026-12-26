FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DB_PATH=/data/pannelli.db
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY docker-entrypoint.sh /usr/local/bin/
RUN pip install --no-cache-dir . \
 && useradd -r -u 10001 pannelli && mkdir /data && chown pannelli /data
# Starts as root only to fix permissions on the mounted /data, then drops to user "pannelli"
VOLUME /data
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["python", "-m", "pannelli"]
