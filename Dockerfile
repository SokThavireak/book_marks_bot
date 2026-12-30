FROM debian:bookworm-slim AS mobile_web
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git unzip xz-utils libglu1-mesa && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch 3.44.8 https://github.com/flutter/flutter.git /opt/flutter
ENV PATH="/opt/flutter/bin:${PATH}"
WORKDIR /src/mobile
COPY mobile/pubspec.yaml mobile/pubspec.lock ./
RUN flutter pub get --enforce-lockfile
COPY mobile/web web
COPY mobile/lib lib
COPY mobile/assets assets
RUN flutter build web --release --no-pub --no-web-resources-cdn --base-href /mobile/ --dart-define=USE_SAME_ORIGIN_PROXY=true

FROM node:22-alpine AS dashboard
WORKDIR /src
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-khm tesseract-ocr-chi-sim && rm -rf /var/lib/apt/lists/*
ENV VIDEO_OCR_LANGUAGE=eng+khm+chi_sim
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home bookmark
COPY backend/ backend/
COPY --from=dashboard /src/dist frontend/dist
COPY --from=mobile_web /src/mobile/build/web frontend/dist/mobile
USER bookmark
EXPOSE 8000
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --no-access-log"]

