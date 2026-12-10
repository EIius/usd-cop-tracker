FROM python:3.12-slim

# Prevent Python from writing .pyc files and enable immediate log streaming
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Bogota

# Install ca-certificates and tzdata for proper SSL and Colombian timezone
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

# Create working directory and app user
WORKDIR /app
RUN useradd -u 1000 -m -s /bin/bash tracker && \
    mkdir -p /app/data && \
    chown -R tracker:tracker /app

# Switch to non-root user
USER tracker

# Copy application files
COPY --chown=tracker:tracker config.py fetcher.py telegram_notifier.py telegram_menu.py tracker.py users.py main.py requirements.txt ./

# Volume for persistent tracking data across container updates
VOLUME ["/app/data"]

# Default command runs continuous monitoring
CMD ["python", "main.py"]
