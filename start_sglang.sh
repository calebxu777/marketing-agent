#!/bin/bash
# ==============================================================================
# SGLang Docker Launcher Script (MolmoWeb-8B)
# This script starts the SGLang server running allenai/MolmoWeb-8B
# inside a Docker container with GPU acceleration enabled.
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
CONTAINER_NAME="sglang-molmo-server"
MODEL_PATH="allenai/MolmoWeb-8B"

# Port Configuration
# TIP: Your GCP VM already allows HTTP traffic on Port 80.
# You can map the server to Port 80 directly so you don't have to add
# new GCP firewall rules!
# Change to "80" to serve over standard HTTP, or leave as "30000" (default SGLang port).
HOST_PORT="30000" 

# GPU Memory Fraction Allocation
# Controls the fraction of total GPU memory allocated to the KV cache + weights.
# For 1 x NVIDIA L4 (24GB VRAM) running MolmoWeb-8B (~16GB), 0.85 is highly recommended
# to prevent OOM errors while maximizing context window length.
MEM_FRACTION="0.85"

# ------------------------------------------------------------------------------
# Running SGLang
# ------------------------------------------------------------------------------
echo -e "${BLUE}[INFO]${NC} Preparing to start SGLang serving ${YELLOW}${MODEL_PATH}${NC}..."

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo -e "${RED}[ERROR]${NC} Docker is not installed on this system. Run './setup_vm.sh' first."
    exit 1
fi

# Stop and remove any existing SGLang container
if [ "$(docker ps -aq -f name=^${CONTAINER_NAME}$)" ]; then
    echo -e "${BLUE}[INFO]${NC} Stopping and removing existing container: ${YELLOW}${CONTAINER_NAME}${NC}..."
    docker stop ${CONTAINER_NAME} >/dev/null 2>&1
    docker rm ${CONTAINER_NAME} >/dev/null 2>&1
fi

echo -e "${BLUE}[INFO]${NC} Launching Docker container..."
echo -e "  - Container Name : ${GREEN}${CONTAINER_NAME}${NC}"
echo -e "  - Model Path     : ${GREEN}${MODEL_PATH}${NC}"
echo -e "  - Public Port    : ${GREEN}${HOST_PORT}${NC} (mapped to internal SGLang port 30000)"
echo -e "  - GPU VRAM Ratio : ${GREEN}${MEM_FRACTION}${NC}"

# Start container
docker run -d \
  --gpus all \
  --shm-size 16g \
  --name "${CONTAINER_NAME}" \
  --restart unless-stopped \
  -p "${HOST_PORT}:30000" \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  -v "$(pwd)":/app \
  -e HF_HUB_ENABLE_HF_TRANSFER=1 \
  --ipc=host \
  lmsysorg/sglang:latest \
  bash -c "python3 /app/patch_molmo.py && python3 -m sglang.launch_server \
    --model-path \"${MODEL_PATH}\" \
    --host 0.0.0.0 \
    --port 30000 \
    --mem-fraction-static \"${MEM_FRACTION}\" \
    --trust-remote-code"

if [ $? -eq 0 ]; then
    echo -e "\n=============================================================================="
    echo -e "${GREEN}[SUCCESS] SGLang container started in the background!${NC}"
    echo -e "To monitor download progress and server logs, run:"
    echo -e "  ${GREEN}docker logs -f ${CONTAINER_NAME}${NC}"
    echo -e ""
    echo -e "Once the server has fully loaded, you can query the API at:"
    echo -e "  ${GREEN}http://<your-vm-external-ip>:${HOST_PORT}/v1/chat/completions${NC}"
    echo -e "=============================================================================="
else
    echo -e "${RED}[ERROR]${NC} Failed to start SGLang Docker container."
    exit 1
fi
