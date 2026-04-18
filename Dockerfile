# Stage 1: Python build
FROM python:3.11-slim AS python-build

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Stage 2: Node.js build
FROM node:18-slim AS node-build

WORKDIR /app

# Install Node.js dependencies
COPY package*.json ./
RUN npm ci --only=production

# Stage 3: Final runtime image
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for graphviz and fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    graphviz \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV NODE_ENV=production

# Copy Python artifacts from python-build stage
COPY --from=python-build /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=python-build /usr/local/bin /usr/local/bin

# Copy Node.js artifacts from node-build stage
COPY --from=node-build /app/node_modules ./node_modules

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p data/outputs logs

# Set up TypeScript CLI entrypoint
RUN npm run build || true

# Default command - CLI entrypoint
ENTRYPOINT ["python", "-m", "src.python.main"]
CMD ["--help"]
