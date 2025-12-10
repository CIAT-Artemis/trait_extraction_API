# Use a slim Python base image
FROM python:3.11-slim

# Set work directory inside container
WORKDIR /app

# Install system dependencies if needed (kept minimal for now)
# RUN apt-get update && apt-get install -y --no-install-recommends \
#     && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the trait_extraction package code
COPY trait_extraction/ trait_extraction/

# Default entrypoint: run the pod CLI.
# Args (like --input-dir) will be appended by whoever runs the container.
ENTRYPOINT ["python", "-m", "trait_extraction.cli.pod_cli"]

