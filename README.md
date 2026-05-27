# MolmoWeb-8B Serving on GCP VM using SGLang

This directory contains everything you need to easily deploy, serve, and query the **MolmoWeb-8B** multimodal model on your GCP VM using **SGLang**. 

## Files Included

1. **`setup_vm.sh`**: Automates installing NVIDIA Drivers, Docker CE, and the NVIDIA Container Toolkit on your Ubuntu 24.04 VM.
2. **`start_sglang.sh`**: Runs SGLang serving `allenai/MolmoWeb-8B` inside Docker under GPU acceleration with optimal memory mapping.
3. **`query_client.py`**: A clean, zero-dependency Python script to call your API with custom prompts and local/remote images.

---

## Step-by-Step Deployment Guide

### Step 1: Upload this Folder to Your VM
From your **local computer**, run the following `gcloud` command to copy this entire directory to your GCP VM instance:

```bash
# Upload to your VM in the 'northamerica-northeast2-b' zone
gcloud compute scp --recurse "c:\Users\Rita\Desktop\marketing_agent" instance-20260527-005715:~/marketing_agent --zone=northamerica-northeast2-b
```
*(If your instance is located in a different zone like `us-central1-c`, simply update the `--zone` argument accordingly).*

---

### Step 2: Connect to Your VM via SSH
Connect to your VM using the Google Cloud SDK:

```bash
gcloud compute ssh instance-20260527-005715 --zone=northamerica-northeast2-b
```

---

### Step 3: Run the VM Setup Script
Once logged into the VM, navigate to the folder, make the scripts executable, and run the system configuration:

```bash
cd ~/marketing_agent
chmod +x setup_vm.sh start_sglang.sh

# Run the setup script to install NVIDIA drivers, Docker, and Container Toolkit
./setup_vm.sh
```

> [!WARNING]
> **REBOOT REQUIRED:** 
> Once `./setup_vm.sh` completes successfully, you **must reboot the VM** to load the newly installed GPU drivers.
> Run the following command:
> ```bash
> sudo reboot
> ```
> Wait a minute, reconnect via SSH (`gcloud compute ssh instance-20260527-005715 ...`), and check the GPU status by running:
> ```bash
> nvidia-smi
> ```
> You should see your **NVIDIA L4** GPU listed and working!

---

### Step 4: Configure the Port & Firewall (Choose Option A or B)

SGLang needs an open port to accept external connections. Your VM has an external IP of `34.130.225.156`.

#### Option A: Serve on Port 80 (Easiest - No Firewall Config Needed)
Since your VM already has **HTTP traffic allowed** (Port 80 is open), you can serve the model directly on Port 80.
1. Open `start_sglang.sh` on your VM (e.g. using `nano start_sglang.sh`).
2. Edit `HOST_PORT="30000"` to `HOST_PORT="80"`.
3. Save and close. SGLang will run inside Docker and bind directly to the open port 80.

#### Option B: Serve on Port 30000 (Standard)
If you prefer SGLang's default port, you must tell GCP to open Port 30000:
1. Run the following command on your **local computer** (not inside the VM) to create a firewall rule allowing TCP ingress on port 30000:
   ```bash
   gcloud compute firewall-rules create sglang-allow-30000 \
       --direction=INGRESS \
       --priority=1000 \
       --network=default \
       --action=ALLOW \
       --rules=tcp:30000 \
       --source-ranges=0.0.0.0/0
   ```

---

### Step 5: Launch SGLang
Inside your VM SSH session, run the launch script:

```bash
cd ~/marketing_agent
./start_sglang.sh
```

To watch the container download the model weights (~16GB) and start the server, follow the Docker logs:
```bash
docker logs -f sglang-molmo-server
```
*(Wait until you see messages indicating the SGLang server is running and listening on port 30000/80).*

---

## How to Query Your New API Endpoint

You can now inject prompt text and images to your served model using the Python client or raw `curl` commands.

### 1. Using the Python Client (Recommended)
On your **local computer**, run the query client. It will automatically convert local images to base64 or pass remote image URLs directly to SGLang.

First, ensure you have the `requests` library:
```bash
pip install requests
```

#### Example A: Describe a Local Screenshot
```bash
python query_client.py --host 34.130.225.156 --port 30000 --image "c:\path\to\your\screenshot.png" --prompt "What is the primary action button in this screenshot?"
```

#### Example B: Describe an Online Image
```bash
python query_client.py --host 34.130.225.156 --port 30000 --image "https://images.unsplash.com/photo-1546069901-ba9599a7e63c" --prompt "Describe the food elements shown in this picture."
```
*(Note: If you used **Option A** to map SGLang to Port 80, change `--port 30000` to `--port 80` in the commands above).*

---

### 2. Using raw `curl` (Command Line)
You can also use a standard HTTP request. For images, we pass a public image URL:

```bash
curl -X POST "http://34.130.225.156:30000/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "allenai/MolmoWeb-8B",
    "messages": [
      {
        "role": "user",
        "content": [
          {
            "type": "text",
            "text": "What is in this picture?"
          },
          {
            "type": "image_url",
            "image_url": {
              "url": "https://images.unsplash.com/photo-1546069901-ba9599a7e63c"
            }
          }
        ]
      }
    ],
    "temperature": 0.2,
    "max_tokens": 300
  }'
```
