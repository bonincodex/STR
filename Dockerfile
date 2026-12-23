# STR Investment Analysis System - Dockerfile
# Version: 3.0.0
# Build: docker build -t str-investment-system .
# Run: docker run -p 8000:8000 str-investment-system

# Build stage
FROM python:3.11-slim as builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Production stage
FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r strapp && useradd -r -g strapp strapp

# Copy Python packages from builder
COPY --from=builder /root/.local /home/strapp/.local
ENV PATH=/home/strapp/.local/bin:$PATH

# Copy application code
COPY --chown=strapp:strapp . .

# Create directories
RUN mkdir -p /app/data /app/logs /app/exports \
    && chown -R strapp:strapp /app

# Switch to non-root user
USER strapp

# Environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production

# Expose port
EXPOSE 8500

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8500/health || exit 1

# Run application
CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8500"]
