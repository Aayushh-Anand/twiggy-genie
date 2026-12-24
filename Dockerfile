# Build the existing React frontend; production has no open demo login.
FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN VITE_ENABLE_DEMO=false npm run build

# Serve FastAPI, MCP and the static browser build in one origin.
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /opt/twiggy
COPY backend/requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt && python -m pip check
COPY backend/ backend/
COPY data/twiggy_genie_v1/ data/twiggy_genie_v1/
COPY --from=frontend-build /build/frontend/dist/ frontend/dist/
COPY deploy/start.sh /opt/twiggy/start.sh
RUN addgroup --system twiggy && adduser --system --ingroup twiggy twiggy
USER twiggy
EXPOSE 10000
CMD ["/bin/sh", "/opt/twiggy/start.sh"]
