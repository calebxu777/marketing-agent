#!/bin/bash
# ==============================================================================
# GCP VM GPU Setup Script (Ubuntu 24.04 Noble)
# This script automates the installation of:
#   1. Stable NVIDIA Drivers (550-server)
#   2. Official Docker CE (non-snap version)
#   3. NVIDIA Container Toolkit (for GPU container pass-through)
# ==============================================================================

# Set up text formatting colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# ------------------------------------------------------------------------------
# 1. System Updates & Prerequisites
# ------------------------------------------------------------------------------
log_info "Updating system package index..."
sudo apt update && sudo apt upgrade -y || { log_error "System update failed"; exit 1; }

log_info "Installing standard prerequisites (curl, git, build-essential)..."
sudo apt install -y curl git wget build-essential ca-certificates gnupg lsb-release || { log_error "Failed to install prerequisites"; exit 1; }

# ------------------------------------------------------------------------------
# 2. Install NVIDIA Drivers
# ------------------------------------------------------------------------------
log_info "Checking for NVIDIA GPU..."
if ! lspci | grep -i nvidia > /dev/null; then
    log_warn "No NVIDIA GPU detected by lspci. Make sure your VM has an attached GPU."
else
    log_success "NVIDIA GPU detected: $(lspci | grep -i nvidia)"
fi

log_info "Installing NVIDIA Driver (nvidia-driver-550-server)..."
sudo apt install -y nvidia-driver-550-server nvidia-dkms-550-server || { log_error "Failed to install NVIDIA drivers"; exit 1; }
log_success "NVIDIA drivers installed successfully!"

# ------------------------------------------------------------------------------
# 3. Install Official Docker CE (Avoiding snap-based Docker)
# ------------------------------------------------------------------------------
log_info "Installing official Docker Engine..."
if command -v docker &> /dev/null; then
    log_warn "Docker is already installed. Skipping installation."
else
    # Retrieve the official Docker installation script
    curl -fsSL https://get.docker.com -o get-docker.sh
    sudo sh get-docker.sh || { log_error "Docker installation failed"; exit 1; }
    rm get-docker.sh
    
    # Enable and start Docker service
    sudo systemctl enable docker
    sudo systemctl start docker
    log_success "Docker CE installed and started successfully!"
fi

# Add current user to docker group (helps run docker commands without sudo)
log_info "Adding the current user to the docker group..."
sudo usermod -aG docker $USER
log_warn "Note: You will need to log out and log back in (or run 'newgrp docker') for docker group changes to take effect."

# ------------------------------------------------------------------------------
# 4. Install NVIDIA Container Toolkit
# ------------------------------------------------------------------------------
log_info "Adding NVIDIA Container Toolkit repository..."
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list

log_info "Installing NVIDIA Container Toolkit..."
sudo apt update
sudo apt install -y nvidia-container-toolkit || { log_error "Failed to install NVIDIA Container Toolkit"; exit 1; }

log_info "Configuring Docker runtime to use NVIDIA driver..."
sudo nvidia-ctk runtime configure --runtime=docker || { log_error "Failed to configure NVIDIA runtime for Docker"; exit 1; }

log_info "Restarting Docker daemon..."
sudo systemctl restart docker
log_success "NVIDIA Container Toolkit installed and Docker configured!"

# ------------------------------------------------------------------------------
# Summary & Next Steps
# ------------------------------------------------------------------------------
echo -e "\n=============================================================================="
log_success "VM setup is complete!"
log_warn "CRITICAL STEP REQUIRED:"
echo -e "You must reboot the VM to load the new NVIDIA GPU drivers."
echo -e "To reboot, run:  ${GREEN}sudo reboot${NC}"
echo -e "After rebooting, check that the GPU is active by running: ${GREEN}nvidia-smi${NC}"
echo -e "=============================================================================="
