FROM node:22-bookworm-slim AS frontend
WORKDIR /web
ENV SCARF_ANALYTICS=false SCARF_NO_ANALYTICS=true
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 ca-certificates && rm -rf /var/lib/apt/lists/*
COPY --from=frontend /usr/local/bin/node /usr/local/bin/node
COPY --from=frontend /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm
WORKDIR /app
ENV SCARF_ANALYTICS=false SCARF_NO_ANALYTICS=true
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY package*.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY backend/ backend/
COPY tooling/ tooling/
COPY --from=frontend /web/dist frontend/dist
ENV PYTHONPATH=/app/backend MOCK_HOST=0.0.0.0 APP_ORIGIN=http://127.0.0.1:8000
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

