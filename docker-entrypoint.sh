#!/bin/sh
set -e
# When started as root (default), make the mounted data dir writable, then drop privileges.
if [ "$(id -u)" = "0" ]; then
  mkdir -p "$(dirname "${DB_PATH:-/data/pannelli.db}")"
  chown -R pannelli:pannelli "$(dirname "${DB_PATH:-/data/pannelli.db}")"
  exec setpriv --reuid=pannelli --regid=pannelli --init-groups "$@"
fi
exec "$@"
