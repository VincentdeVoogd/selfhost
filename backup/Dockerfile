# Dump-container: maakt elke nacht consistente kopieën van de databases,
# zodat de backup nooit een database meeneemt die net aan het schrijven is.
# pg_dump 17 komt uit dezelfde versie als de Mealie-database.
FROM postgres:17-alpine
RUN apk add --no-cache sqlite tzdata
COPY dump.sh /usr/local/bin/dump.sh
ENTRYPOINT ["/bin/sh", "/usr/local/bin/dump.sh"]
