FROM python:3.12.12-slim-bookworm
RUN apt-get update && apt-get install --no-install-recommends -y gosu \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 anth && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin anth
WORKDIR /app
COPY engine /app/engine
COPY dist /app/dist
COPY scripts/entrypoint.sh /app/entrypoint.sh
RUN chmod 755 /app/entrypoint.sh && chown -R anth:anth /app
ENV PYTHONUNBUFFERED=1 ANTH_BIND_HOST=0.0.0.0 ANTH_STAGE_STATE=/data
EXPOSE 8788
ENTRYPOINT ["/app/entrypoint.sh"]
