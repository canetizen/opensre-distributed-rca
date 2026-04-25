# Multi-service Dockerfile parameterized by SERVICE_NAME.
#
# CycloneDDS Python wheels are source-only; we must build the CycloneDDS C
# library first so the Python package can link against it. The first layer
# is heavy (~3 min) but caches across every CMS service rebuild.
#
# Created by: Mustafa Can Caliskan
# Date: 2026-04-25

FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CYCLONEDDS_HOME=/opt/cyclonedds \
    PATH=/opt/cyclonedds/bin:/usr/local/bin:/usr/bin:/bin \
    LD_LIBRARY_PATH=/opt/cyclonedds/lib

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        cmake \
        git \
        curl \
        ca-certificates \
        iproute2 \
        iputils-ping \
        procps \
    && rm -rf /var/lib/apt/lists/*

# --- CycloneDDS C library --------------------------------------------------
ARG CYCLONEDDS_VERSION=0.10.5
RUN git clone --depth 1 --branch "${CYCLONEDDS_VERSION}" \
        https://github.com/eclipse-cyclonedds/cyclonedds.git /tmp/cyclonedds \
 && cmake -S /tmp/cyclonedds -B /tmp/cyclonedds/build \
        -DCMAKE_INSTALL_PREFIX="${CYCLONEDDS_HOME}" \
        -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_IDLC=ON \
        -DBUILD_TESTING=OFF \
        -DENABLE_SECURITY=OFF \
        -DENABLE_SSL=OFF \
 && cmake --build /tmp/cyclonedds/build --target install --parallel "$(nproc)" \
 && rm -rf /tmp/cyclonedds

# --- Python dependency layer (cache-friendly) -----------------------------
COPY pyproject.toml README.md ./
COPY shared_lib/__init__.py ./shared_lib/__init__.py
RUN pip install --upgrade pip \
    && pip install --no-deps -e . \
    && pip install \
        cyclonedds==0.10.5 \
        pydantic==2.7.4 \
        pydantic-settings==2.3.4 \
        structlog==24.2.0 \
        prometheus-client==0.20.0 \
        opentelemetry-api==1.25.0 \
        opentelemetry-sdk==1.25.0 \
        opentelemetry-exporter-otlp==1.25.0 \
        fastapi==0.111.0 \
        uvicorn[standard]==0.30.1 \
        numpy==1.26.4

# --- source code layer ----------------------------------------------------
COPY shared_lib/ ./shared_lib/
COPY services/ ./services/
COPY shared/ ./shared/

ARG SERVICE_NAME
ENV CMS_PY_MODULE=${SERVICE_NAME} \
    CYCLONEDDS_URI=file:///app/shared/cyclonedds.xml

# CMS_PY_MODULE is baked at build time and never overridden by runtime env.
# The logical service name (with hyphen) lives in SERVICE_NAME at runtime.
ENTRYPOINT ["sh", "-c", "exec python -m services.${CMS_PY_MODULE}.main"]
