
# ============================================
# STAGE 1: BUILDER
# ============================================
FROM python:3.13-slim-trixie AS builder

ENV VIRTUAL_ENV=/venv
ENV PATH="/venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Match the Python path expected by Distroless
RUN ln -s /usr/local/bin/python /usr/bin/python \
    && /usr/bin/python -m venv /venv

WORKDIR /build

# Install Python dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Prepare persistent database directory ownership
RUN mkdir -p /app/data \
    && chown -R 65532:65532 /app/data


# ============================================
# STAGE 2: DISTROLESS RUNTIME
# ============================================
FROM gcr.io/distroless/python3-debian13:nonroot AS runtime

ENV PATH="/venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=5000
ENV TRAVEL_DB=/app/data/travel.db

WORKDIR /app

# Copy Python virtual environment
COPY --from=builder /venv /venv

# Copy application code
COPY --chown=65532:65532 backend/ ./backend/
COPY --chown=65532:65532 frontend/ ./frontend/

# Copy database directory with non-root ownership
COPY --from=builder --chown=65532:65532 /app/data ./data

# Explicit non-root identity
USER 65532:65532

EXPOSE 5000

# Distroless has no shell: use exec-form health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["/venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/api/health', timeout=3)"]

# Distroless Python entrypoint is overridden to use the virtualenv interpreter
ENTRYPOINT ["/venv/bin/python"]

CMD ["-m", "gunicorn", "--chdir", "backend", "--bind", "0.0.0.0:5000", "--workers", "1", "--access-logfile", "-", "--error-logfile", "-", "app:create_app()"]
