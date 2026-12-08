#!/bin/sh
set -eu
: "${ANTH_STAGE_TOKEN:?Set ANTH_STAGE_TOKEN as a Railway secret}"
: "${ANTH_STAGE_STATE:=/data}"
mkdir -p "$ANTH_STAGE_STATE"
chown anth:anth "$ANTH_STAGE_STATE"
exec gosu anth:anth python3 /app/engine/garden_stage.py
