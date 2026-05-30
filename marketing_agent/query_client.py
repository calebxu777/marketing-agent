#!/usr/bin/env python3
# ==============================================================================
# SGLang MolmoWeb-8B Multimodal API Client
# This script sends a text prompt and an image (local file or URL)
# to your running SGLang service using the OpenAI-compatible API.
# ==============================================================================

import argparse
import base64
import json
import mimetypes
import os
import sys
import time

# Attempt to import requests
try:
    import requests
except ImportError:
    print("[ERROR] 'requests' library is required. Please install it using: pip install requests")
    sys.exit(1)


def encode_local_image(image_path):
    """
    Reads a local image file and returns a base64 Data URL.
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Local image file not found: {image_path}")

    # Detect MIME type (e.g. image/png, image/jpeg)
    mime_type, _ = mimetypes.guess_type(image_path)
    if not mime_type:
        mime_type = "image/jpeg"  # Default fallback

    with open(image_path, "rb") as image_file:
        encoded_string = base64.b64encode(image_file.read()).decode("utf-8")

    return f"data:{mime_type};base64,{encoded_string}"


def query_molmo(endpoint, prompt, image_input=None, temperature=0.2, max_tokens=500):
    """
    Sends the request to the SGLang OpenAI-compatible endpoint.
    """
    # 1. Construct the message content list
    content_list = []
    
    # Add text prompt
    content_list.append({
        "type": "text",
        "text": prompt
    })

    # Add image if provided
    if image_input:
        if image_input.startswith("http://") or image_input.startswith("https://"):
            # Image is a remote URL
            print(f"[INFO] Using remote image URL: {image_input}")
            image_url_payload = image_input
        else:
            # Image is a local file path
            print(f"[INFO] Encoding local image file: {image_input}")
            try:
                image_url_payload = encode_local_image(image_input)
            except Exception as e:
                print(f"[ERROR] Failed to read/encode local image: {e}")
                sys.exit(1)
        
        content_list.append({
            "type": "image_url",
            "image_url": {
                "url": image_url_payload
            }
        })

    # 2. Build the full payload
    payload = {
        "model": "allenai/MolmoWeb-8B",
        "messages": [
            {
                "role": "user",
                "content": content_list
            }
        ],
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    headers = {
        "Content-Type": "application/json"
    }

    url = f"{endpoint.rstrip('/')}/v1/chat/completions"
    print(f"[INFO] Sending POST request to: {url}")
    
    start_time = time.time()
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=90)
        duration = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            answer = result["choices"][0]["message"]["content"]
            print(f"[SUCCESS] Received response in {duration:.2f} seconds!")
            return answer
        else:
            print(f"[ERROR] API responded with status code {response.status_code}")
            print(response.text)
            sys.exit(1)
            
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Connection failed: {e}")
        print("[TIP] Ensure your SGLang container is running and the port/firewall is properly configured.")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Query MolmoWeb-8B served by SGLang.")
    parser.add_argument(
        "--host", 
        type=str, 
        default="34.130.225.156", 
        help="External IP address of your GCP VM (default: 34.130.225.156)"
    )
    parser.add_argument(
        "--port", 
        type=str, 
        default="30000", 
        help="SGLang port (default: 30000, or 80 if mapped to HTTP)"
    )
    parser.add_argument(
        "--prompt", 
        type=str, 
        default="Describe what you see in this image and identify any interactive web elements.",
        help="Text prompt for the model"
    )
    parser.add_argument(
        "--image", 
        type=str, 
        help="Path to a local image file (e.g., screenshot.png) or a public image URL"
    )
    parser.add_argument(
        "--temp", 
        type=float, 
        default=0.2, 
        help="Temperature for generation (default: 0.2)"
    )
    parser.add_argument(
        "--max-tokens", 
        type=int, 
        default=500, 
        help="Maximum tokens to generate (default: 500)"
    )

    args = parser.parse_args()

    endpoint = f"http://{args.host}:{args.port}"
    
    print("=" * 60)
    print("             M O L M O W E B  -  8 B   C L I E N T            ")
    print("=" * 60)
    print(f"Endpoint:    {endpoint}")
    print(f"Prompt:      {args.prompt}")
    if args.image:
        print(f"Image:       {args.image}")
    else:
        print("Image:       None (Running text-only inference)")
    print("-" * 60)

    response = query_molmo(
        endpoint=endpoint,
        prompt=args.prompt,
        image_input=args.image,
        temperature=args.temp,
        max_tokens=args.max_tokens
    )

    print("\n" + "=" * 60)
    print("                         R E S P O N S E                       ")
    print("=" * 60)
    print(response)
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
