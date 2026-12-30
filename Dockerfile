FROM python:3.12-slim

WORKDIR /app

# Install uv for fast dependency resolution
RUN pip install --no-cache-dir uv

# Copy dependencies first for Docker layer caching
COPY pyproject.toml uv.lock ./

# Install production dependencies
RUN uv sync --frozen --no-dev --extra observability

# Run as a non-root user
RUN useradd --create-home appuser
USER appuser
ENV UV_CACHE_DIR=/tmp/uv-cache

# Copy application source code and frontend
COPY src ./src
COPY frontend ./frontend
COPY docs ./docs

EXPOSE 7860

CMD ["sh", "-c", ".venv/bin/python -m uvicorn src.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
