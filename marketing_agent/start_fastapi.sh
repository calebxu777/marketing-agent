#!/bin/bash
# ==============================================================================
# FastAPI Docker Build & Launch Script (MolmoWeb-8B)
# This script builds the custom PyTorch + FastAPI container and runs it 
# with GPU acceleration enabled.
# ==============================================================================

# Set up text formatting colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# ------------------------------------------------------------------------------
# Configuration (Adjust if needed)
# ------------------------------------------------------------------------------
IMAGE_NAME="fastapi-molmo"
CONTAINER_NAME="fastapi-molmo-server"

# Port Configuration
# TIP: Your GCP VM already allows HTTP traffic on Port 80.
# Change to "80" to serve over standard HTTP, or leave as "30000" (default port).
HOST_PORT="80" 

# ------------------------------------------------------------------------------
# Execution
# ------------------------------------------------------------------------------
echo -e "${BLUE}[INFO]${NC} Preparing to deploy FastAPI server for MolmoWeb-8B..."

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo -e "${RED}[ERROR]${NC} Docker is not installed on this system. Run './setup_vm.sh' first."
    exit 1
fi

# Stop and remove any existing container
if [ "$(docker ps -aq -f name=^${CONTAINER_NAME}$)" ]; then
    echo -e "${BLUE}[INFO]${NC} Stopping and removing existing container: ${YELLOW}${CONTAINER_NAME}${NC}..."
    docker stop ${CONTAINER_NAME} >/dev/null 2>&1
    docker rm ${CONTAINER_NAME} >/dev/null 2>&1
fi

# 1. Build the custom Docker image
echo -e "${BLUE}[INFO]${NC} Building Docker image ${GREEN}${IMAGE_NAME}:latest${NC}..."
docker build --no-cache -t "${IMAGE_NAME}:latest" .

if [ $? -ne 0 ]; then
    echo -e "${RED}[ERROR]${NC} Docker build failed. Check the error log above."
    exit 1
fi

# 2. Run the container
echo -e "\n${BLUE}[INFO]${NC} Launching Docker container..."
echo -e "  - Container Name : ${GREEN}${CONTAINER_NAME}${NC}"
echo -e "  - Public Port    : ${GREEN}${HOST_PORT}${NC} (mapped to internal FastAPI port 30000)"

docker run -d \
  --gpus all \
  --shm-size 16g \
  --name "${CONTAINER_NAME}" \
  --restart unless-stopped \
  -p "${HOST_PORT}:30000" \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  --ipc=host \
  "${IMAGE_NAME}:latest"

if [ $? -eq 0 ]; then
    echo -e "\n=============================================================================="
    echo -e "${GREEN}[SUCCESS] FastAPI Molmo server started in the background!${NC}"
    echo -e "To monitor download progress, setup patches, and server logs, run:"
    echo -e "  ${GREEN}docker logs -f ${CONTAINER_NAME}${NC}"
    echo -e ""
    echo -e "Once the server is fully loaded (status OK), you can query the API at:"
    echo -e "  ${GREEN}http://<your-vm-external-ip>:${HOST_PORT}/v1/chat/completions${NC}"
    echo -e "=============================================================================="
else
    echo -e "${RED}[ERROR]${NC} Failed to start Docker container."
    exit 1
fi
