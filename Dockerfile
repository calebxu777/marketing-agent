# ==============================================================================
# Dockerfile for serving MolmoWeb-8B using FastAPI and PyTorch
# ==============================================================================

# Use official PyTorch GPU runtime as base (includes CUDA 12.4 and PyTorch 2.6.0)
FROM pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime

# Set system-level environment variables
ENV PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# Install standard system requirements (like git and curl)
RUN apt-get update && apt-get install -y \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy and install python dependencies
COPY requirements.txt /app/
RUN /opt/conda/bin/pip install --no-cache-dir -r requirements.txt

# Copy server and patching files
COPY serve_molmo.py patch_molmo.py /app/

# Expose the internal port (30000)
EXPOSE 30000

# Run the patcher script to bypass the transformers keyword bug, 
# then start the FastAPI model server!
CMD ["bash", "-c", "/opt/conda/bin/python patch_molmo.py && /opt/conda/bin/python serve_molmo.py"]
