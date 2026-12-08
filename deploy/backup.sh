#!/bin/sh
# Nightly PostgreSQL backup. Cron example:  0 2 * * * /srv/hakio/deploy/backup.sh
# Copy the files OFF this server too (object storage / another host) and test a restore regularly.
set -e
mkdir -p backups
f="backups/hakio-$(date +%F-%H%M).sql.gz"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "$f"
find backups -name 'hakio-*.sql.gz' -mtime +14 -delete
echo "Wrote $f"
# Restore:  gunzip -c backups/FILE.sql.gz | docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" "$POSTGRES_DB"'
