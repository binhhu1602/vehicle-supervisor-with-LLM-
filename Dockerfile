# SmartLight Control Center: one container = FastAPI backend + built React frontend.
#   docker build -t smartlight .                               # mock mode (no SUMO)
#   docker build -t smartlight --build-arg INSTALL_SUMO=true .  # + SUMO/TransSimHub for SIM_MODE=real
#   docker build -t smartlight --build-arg INSTALL_MODEL=true . # + trained detector (CPU PyTorch + ultralytics);
#                                                               #   mount the weights: ./models:/app/models:ro

FROM node:20-alpine AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY contracts/ /src/contracts/
RUN npm run build

FROM python:3.11-slim
ARG INSTALL_SUMO=false
ARG INSTALL_MODEL=false
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FRONTEND_DIST=/app/frontend/dist \
    DATABASE_URL=sqlite:////data/smartlight.db \
    RESULTS_DIR=/data/results \
    SUMO_HOME=/usr/local/lib/python3.11/site-packages/sumo
RUN apt-get update && apt-get install -y --no-install-recommends git libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
COPY requirements-sim.txt ./
COPY vision/requirements-model.txt vision/requirements-model.txt
RUN pip install -r backend/requirements.txt && \
    if [ "$INSTALL_SUMO" = "true" ]; then pip install -r requirements-sim.txt; fi && \
    if [ "$INSTALL_MODEL" = "true" ]; then \
      pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
      pip install -r vision/requirements-model.txt; fi
COPY la_light/ la_light/
COPY vision/ vision/
COPY backend/ backend/
COPY scenarios/ scenarios/
COPY contracts/ contracts/
COPY analyze_tsc_results.py ./
COPY --from=web /src/frontend/dist frontend/dist
RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
