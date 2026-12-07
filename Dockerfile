# ── Builder stage ────────────────────────────────────────────────────────────
FROM python:3.11-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    cmake \
    libeigen3-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv for fast, deterministic dependency resolution
RUN curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="/usr/local/bin" sh

# Copy dependency files
COPY pyproject.toml ./
COPY requirements-lock.txt ./
COPY src/ ./src/

# Create virtual environment and install dependencies (core + prod extras)
RUN uv venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# Install the frozen dependency set, then the project itself with resolution
# disabled: every version is pinned and hashed in requirements-lock.txt, so the
# image runs exactly what CI tested instead of whatever resolves on build day.
RUN uv pip install --require-hashes -r requirements-lock.txt \
    && uv pip install -e . --no-deps

# The numba cache key carries the target CPU name and feature string (numba's
# codegen magic tuple), so entries baked on the build host are invisible to a
# runtime host that reports different ones. Pin both stages to the same
# baseline: x86-64-v3 keeps AVX2, FMA and BMI2, which every cloud host Render
# can land on supports. A host without AVX2 would fault rather than run slow.
ENV NUMBA_CPU_NAME="x86-64-v3"
ENV NUMBA_CPU_FEATURES=""

# Compile the full-car numba kernels into the image. NUMBA_CACHE_DIR is a path
# inside the image, not /tmp: the container's /tmp is recreated with every
# instance, so a cache there is gone by the time a customer's first solve runs
# and the six @njit(cache=True) kernels in physics/full_car.py are compiled
# inside that request. Measured on the Render production build on 2026-12-06:
# about 24 s for the first solve, about 2 s for the second on the same process.
ENV NUMBA_CACHE_DIR="/app/.numba_cache"
RUN mkdir -p /app/.numba_cache \
    && python -m suspensionlab.physics.warm_numba_cache \
    && find /app/.numba_cache -name '*.nbi' | wc -l

# Compile native C++ kinematics core for Linux target (fails hard if compiler, Eigen, or pybind11 is missing)
RUN rm -f src/suspensionlab/physics/kinematics_core*.so \
    && cmake -B /tmp/kinematics_build -S src/kinematics_cpp -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
    && cmake --build /tmp/kinematics_build --config Release \
    && ls -la src/suspensionlab/physics/kinematics_core*.so

# ── Runtime stage ────────────────────────────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# Create non-root user and group
RUN groupadd --gid 1001 appgroup \
    && useradd --uid 1001 --gid appgroup --shell /bin/false --no-create-home appuser

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application code and migration config with correct ownership from builder
COPY --chown=appuser:appgroup --from=builder /app/src/ /app/src/
# The compiled numba kernels baked in the builder stage, readable by appuser.
COPY --chown=appuser:appgroup --from=builder /app/.numba_cache /app/.numba_cache
COPY --chown=appuser:appgroup --from=builder /app/src/suspensionlab/physics/kinematics_core*.so /app/src/suspensionlab/physics/
COPY --chown=appuser:appgroup alembic/ /app/alembic/
COPY --chown=appuser:appgroup alembic.ini /app/
COPY --chown=appuser:appgroup scripts/verify_numba_cache_hit.py /app/verify_numba_cache_hit.py

# Image build identity, published by /health and /ready (no secrets, UTC).
#
# The commit and the build time are written by one step whose cache key includes the
# commit, so a new commit re-runs the step and the two can never disagree. Without that
# the step's only inputs are the layers above it: a commit that changes nothing the image
# copies (a frontend-only change) leaves every one of them identical, Docker reuses this
# layer, and the image keeps the previous build's time beside a platform commit variable
# that did move - a pair that describes a build which never happened. Render caches
# intermediate layers and passes a service's environment variables to the build as
# arguments, and RENDER_GIT_COMMIT is available at build time, so either name carries it.
ARG GIT_COMMIT=""
ARG RENDER_GIT_COMMIT=""
RUN stamp="${GIT_COMMIT:-${RENDER_GIT_COMMIT:-}}"; \
    printf '%s\n' "$stamp" > /app/BUILD_COMMIT \
    && date -u +%Y-%m-%dT%H:%M:%SZ > /app/BUILD_TIME

# Environment configuration
ENV PYTHONPATH="/app/src"
ENV ENVIRONMENT="PROD"
# Real build id for reports and signed records (wave 54). Empty means the app reports
# UNSET. Declared above, next to the stamp it keys, so the value is not reset here.
ENV GIT_COMMIT=${GIT_COMMIT}
ENV PYTHONUNBUFFERED=1
# Baked at build time (builder stage) so a cold instance loads the kernels
# instead of compiling them; the path must match the one the builder warmed.
ENV NUMBA_CACHE_DIR="/app/.numba_cache"
# Same pin as the builder stage: the cache key carries the CPU name and feature
# string, so the runtime must report the ones the cache was baked against.
ENV NUMBA_CPU_NAME="x86-64-v3"
ENV NUMBA_CPU_FEATURES=""

# Documentation only; the real port comes from $PORT at run time (see CMD).
EXPOSE 7860 8000

# Drop privileges to non-root appuser
USER appuser

# Fail the build if this stage cannot use the cache the builder baked. The
# assertion solves once in a fresh process with numba's cache diagnostics on and
# fails if any entry was written instead of loaded, so a cache this host would
# not read never reaches a customer's first solve.
RUN python /app/verify_numba_cache_hit.py

# Exec form CMD for clean SIGTERM / SIGINT signal propagation
# The host-provided port wins: Render and Cloud Run inject $PORT, a Hugging Face
# Docker Space expects 7860 and sets nothing. docker-compose and the Helm chart
# pin PORT=8000 so their published port is unchanged.
CMD ["sh", "-c", "exec python -m uvicorn suspensionlab.backend.api.main:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
