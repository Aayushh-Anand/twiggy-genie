# Build the existing client without changing its Vite version or dependencies.
FROM node:22-bookworm-slim AS client-build
WORKDIR /build/client
COPY client/package.json client/package-lock.json ./
RUN npm ci
COPY client/ ./
RUN VITE_ENABLE_DEMO=true npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /opt/twiggy
COPY backend/requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir -r /tmp/requirements.txt && python -m pip check
COPY backend/ backend/
COPY data/twiggy_genie_v1/ data/twiggy_genie_v1/
COPY --from=client-build /build/client/dist/ client/dist/
COPY deploy/start.sh /opt/twiggy/start.sh
RUN addgroup --system twiggy && adduser --system --ingroup twiggy twiggy
USER twiggy
EXPOSE 10000
CMD ["/bin/sh", "/opt/twiggy/start.sh"]
