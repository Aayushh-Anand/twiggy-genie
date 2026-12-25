#!/bin/sh
set -eu
cd /opt/twiggy/backend
export APP_ENV=production
export ENABLE_TEST_TOKEN_ENDPOINT=true
export GENIE_MCP_URL="http://127.0.0.1:${PORT:-10000}/mcp"
# Render supplies the exact public origin. No wildcard host/origin exceptions.
if [ -n "${RENDER_EXTERNAL_HOSTNAME:-}" ]; then
  export MCP_ALLOWED_HOSTS="${MCP_ALLOWED_HOSTS:+$MCP_ALLOWED_HOSTS,}$RENDER_EXTERNAL_HOSTNAME"
fi
if [ -n "${RENDER_EXTERNAL_URL:-}" ]; then
  export MCP_ALLOWED_ORIGINS="${MCP_ALLOWED_ORIGINS:+$MCP_ALLOWED_ORIGINS,}$RENDER_EXTERNAL_URL"
fi
# Accept a standard hosted PostgreSQL URL without exposing credentials.
case "${DATABASE_URL:-}" in
  postgresql://*) export DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgresql://}";;
  postgres://*) export DATABASE_URL="postgresql+psycopg://${DATABASE_URL#postgres://}";;
  postgresql+psycopg://*) ;;
  *) echo "Configure DATABASE_URL for PostgreSQL" >&2; exit 1;;
esac
python -m alembic upgrade head
python -m scripts.init_deploy_db
exec python -m uvicorn app.hosted:app --host 0.0.0.0 --port "${PORT:-10000}" --workers 1
