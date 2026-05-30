# MolmoWeb-8B Serving on GCP VM (FastAPI + PyTorch GPU)

This directory contains the custom **FastAPI + PyTorch** serving stack to deploy, run, and query the **MolmoWeb-8B** multimodal model (a state-of-the-art vision-language model for browser automation) on your GCP VM under GPU acceleration.

By hosting using standard PyTorch in a custom GPU-enabled Docker container, we bypass the lack of native support in SGLang for the new `Molmo2` architecture while providing a standard **OpenAI-compatible** API endpoint and high-performance **direct output** endpoints for downstream integrations.

---

## Files Deployed on the VM

1. **`serve_molmo.py`**: FastAPI serving script containing:
   - standard OpenAI-compatible `/v1/chat/completions` endpoint.
   - direct `GET /get_output` endpoint to fetch the raw text string of the most recent inference.
   - direct `POST /get_output` simplified endpoint to execute flat, wrapper-free model queries.
2. **`patch_molmo.py`**: Surgical patcher that automatically patches Hugging Face's `processing_molmo2.py` at runtime to fix the `TypeError` keyword argument validation bug.
3. **`Dockerfile`**: Builds a CUDA-enabled Python environment using `pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime`.
4. **`start_fastapi.sh`**: Automated deployment orchestrator that builds the Docker image and launches the server on host Port **`80`** (HTTP), mounting host directory `~/.cache/huggingface` to persist cached weights.
5. **`query_client.py`**: Local python utility client to query the OpenAI-compatible endpoint with custom prompts and screenshots.

---

## Direct HTTP Endpoint Documentation

Your server runs on public IP **`34.130.225.156`** on Port **`80`** (no GCP firewall configuration needed since standard HTTP is pre-authorized).

### 1. OpenAI Chat Completions Specification (`POST /v1/chat/completions`)
Matches standard OpenAI endpoint payload formats.
* **URL**: `POST http://34.130.225.156/v1/chat/completions`
* **JSON Payload**:
  ```json
  {
    "model": "allenai/MolmoWeb-8B",
    "messages": [
      {
        "role": "user",
        "content": [
          {
            "type": "text",
            "text": "Go to the search bar"
          },
          {
            "type": "image_url",
            "image_url": {
              "url": "data:image/png;base64,iVBORw0KGgoAAAANSUh..."
            }
          }
        ]
      }
    ],
    "temperature": 0.2,
    "max_tokens": 500
  }
  ```
* **JSON Response**:
  ```json
  {
    "id": "chatcmpl-a90104...",
    "object": "chat.completion",
    "created": 1716781283,
    "model": "allenai/MolmoWeb-8B",
    "choices": [
      {
        "index": 0,
        "message": {
          "role": "assistant",
          "content": " and type in 'Python'... <action_json>"
        },
        "finish_reason": "stop"
      }
    ]
  }
  ```

---

### 2. Fetch Latest Inference (`GET /get_output`)
Returns the raw text/action output of the **most recent** inference processed by the server. Highly useful for polling or grabbing results in a downstream pipeline.
* **URL**: `GET http://34.130.225.156/get_output`
* **JSON Response**:
  ```json
  {
    "output": " and type in 'Python' to find relevant courses or documentation. Use the search bar to look for 'Python' to see if there are any specific results or suggestions that appear. This will help you navigate to the Python programming language page.\", \"action\": {\"name\": \"click\", \"x\": 49.8, \"y\": 5.4, \"Wikipedia: Python (programming language)\"}}"
  }
  ```
* **Command Line Example**:
  ```powershell
  curl.exe -i http://34.130.225.156/get_output
  ```

---

### 3. Simplified Direct Inference (`POST /get_output`)
A streamlined prediction endpoint that takes a flat JSON prompt and optional image, runs GPU inference, updates the global state, and returns the raw output string directly (bypassing OpenAI nesting schemas).
* **URL**: `POST http://34.130.225.156/get_output`
* **Headers**: `Content-Type: application/json`
* **JSON Payload**:
  ```json
  {
    "prompt": "Go to the search bar",
    "image": "data:image/png;base64,...",  // Optional base64 or public HTTP URL
    "temperature": 0.2,                   // Optional
    "max_tokens": 500                    // Optional
  }
  ```
* **JSON Response**:
  ```json
  {
    "output": " and type in 'Python' to find... <action_json>"
  }
  ```
* **Python Example**:
  ```python
  import requests

  payload = {
      "prompt": "Go to the search bar"
  }
  response = requests.post("http://34.130.225.156/get_output", json=payload)
  print(response.json()["output"])
  ```

---

## System Status & GPU Allocation

- **GPU Requirement**: NVIDIA L4 (24GB VRAM). The server loads the weights in `bfloat16` precision, occupying **`~16.7 GB`** of VRAM, leaving ~8GB of memory headroom for active batching and token generation.
- **Port Mapping**: Container internal port `30000` is mapped to host External Port `80` inside `start_fastapi.sh`.
- **Health Check**: `GET http://34.130.225.156/health` returns `"OK"` when server model is fully initialized and active on GPU.
- **System Monitoring**: To view model loading status or execution logs on the VM:
  ```bash
  docker logs -f fastapi-molmo-server
  ```

---

## Querying from Another Computer (e.g., a friend's house)

Because the VM is hosted publicly on GCP and exposed via the standard HTTP Port **`80`**, any computer in the world with an internet connection can use this API.

### Steps:
1. Copy the **`query_client.py`** file to the target computer.
2. Open a terminal on the target computer and install the requests library:
   ```bash
   pip install requests
   ```
3. Run the query script pointing to your VM's public IP address:
   ```bash
   python query_client.py --host 34.130.225.156 --port 80 --image "screenshot.png" --prompt "Go to the search bar"
   ```

