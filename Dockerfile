FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN curl -LsSf https://astral.sh/uv/install.sh | sh
ENV PATH="/root/.local/bin:$PATH"

# Set working directory
WORKDIR /app

# Copy project files
COPY pyproject.toml .
COPY fda_engine/ ./fda_engine/
COPY config/ ./config/

# Install dependencies
RUN uv sync --no-dev

# Create data directories
RUN mkdir -p /data/raw /data/parquet /data/cache /var/log/fda-engine

# Expose metrics port
EXPOSE 9090

# Default command
CMD ["uv", "run", "fda-engine", "--help"]
