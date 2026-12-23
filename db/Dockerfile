FROM postgres:16-alpine

# init.sql выполняется официальным entrypoint-ом PostgreSQL один раз —
# при создании пустого каталога данных (нового тома db_data).
COPY init.sql /docker-entrypoint-initdb.d/01-init.sql

EXPOSE 5432
