# ParkMatch en un solo contenedor: compila el frontend y lo sirve desde FastAPI.

# 1) Frontend
FROM node:20-alpine AS frontend
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# 2) Backend + frontend compilado
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=frontend /front/dist ./static

# Al arrancar: crea las tablas o aplica migraciones, carga los datos demo si la base está
# vacía y levanta la API. Render indica el puerto en $PORT.
CMD ["sh", "-c", "python seed.py --si-vacia && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
