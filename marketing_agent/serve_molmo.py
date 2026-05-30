#!/usr/bin/env python3
# ==============================================================================
# FastAPI OpenAI-Compatible Server for allenai/MolmoWeb-8B
# This server hosts the MolmoWeb-8B vision-language model using PyTorch
# and exposes a standardized OpenAI-compatible API endpoint.
# ==============================================================================

import base64
from contextlib import asynccontextmanager
import io
import os
import time
from typing import List, Optional, Union
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import requests
import torch
from PIL import Image

# Import HuggingFace libraries
try:
    from transformers import AutoModelForImageTextToText, AutoProcessor
except ImportError:
    print("[ERROR] HuggingFace 'transformers' is not installed. Run pip install -r requirements.txt first.")
    raise

# Global placeholders for the model and processor
model = None
processor = None
last_output = ""

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Handles startup and shutdown events, specifically model loading in bfloat16 onto the GPU.
    """
    global model, processor
    print("=" * 60)
    print("      L O A D I N G   M O L M O W E B  -  8 B   M O D E L     ")
    print("=" * 60)
    
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"[INFO] Target Device: {device.upper()}")
    
    start_time = time.time()
    try:
        # Load processor (trust_remote_code=True is required for custom preprocessor scripts)
        print("[INFO] Loading AutoProcessor...")
        processor = AutoProcessor.from_pretrained(
            "allenai/MolmoWeb-8B", 
            trust_remote_code=True
        )
        
        # Load model weights in bfloat16 to fit perfectly on the 24GB L4 GPU VRAM
        print("[INFO] Loading Model weights (bfloat16)...")
        model = AutoModelForImageTextToText.from_pretrained(
            "allenai/MolmoWeb-8B",
            trust_remote_code=True,
            torch_dtype=torch.bfloat16,
            device_map="auto"
        )
        
        duration = time.time() - start_time
        print(f"[SUCCESS] MolmoWeb-8B Model loaded in {duration:.2f} seconds!")
        print("=" * 60)
    except Exception as e:
        print(f"[FATAL] Failed to load model weights: {e}")
        print("=" * 60)
        raise e
        
    yield
    
    # Cleanup on shutdown
    print("[INFO] Shutting down server, clearing GPU memory...")
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

# Initialize FastAPI App
app = FastAPI(
    title="MolmoWeb-8B FastAPI Server",
    description="OpenAI-compatible endpoints for AllenAI's MolmoWeb-8B Vision-Language Model",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for browser integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ------------------------------------------------------------------------------
# Pydantic Schemas matching OpenAI Chat Completions Spec
# ------------------------------------------------------------------------------
class ImageUrlPayload(BaseModel):
    url: str

class MessageContent(BaseModel):
    type: str = Field(..., description="Type of content block ('text' or 'image_url')")
    text: Optional[str] = Field(None, description="The prompt text string")
    image_url: Optional[ImageUrlPayload] = Field(None, description="The image URL wrapper object")

class ChatMessage(BaseModel):
    role: str = Field(..., description="Role of the sender ('user', 'assistant')")
    content: Union[str, List[MessageContent]] = Field(..., description="Message text or block array")

class ChatCompletionRequest(BaseModel):
    model: str = Field("allenai/MolmoWeb-8B", description="Model name to verify")
    messages: List[ChatMessage] = Field(..., description="List of messages in chronological order")
    temperature: Optional[float] = Field(0.2, description="Generation temperature (0.0 to 1.0)")
    max_tokens: Optional[int] = Field(500, description="Maximum tokens to generate")


# ------------------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------------------
@app.get("/health")
def health_check():
    """
    Checks if the model has successfully loaded and is ready for inference.
    """
    if model is not None and processor is not None:
        return "OK"
    raise HTTPException(status_code=503, detail="Model is still initializing.")

@app.get("/v1/models")
def list_models():
    """
    Exposes loaded models list in OpenAI format.
    """
    return {
        "object": "list",
        "data": [
            {
                "id": "allenai/MolmoWeb-8B",
                "object": "model",
                "created": int(time.time()),
                "owned_by": "allenai"
            }
        ]
    }

@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    """
    Serves the chat completions request by parsing texts and base64/url images,
    running forward pass, and formatting OpenAI output.
    """
    if model is None or processor is None:
        raise HTTPException(status_code=503, detail="Model is still initializing.")

    start_time = time.time()
    
    # 1. Parse texts and extract images
    prompt_text = ""
    pil_images = []
    
    try:
        for message in request.messages:
            if isinstance(message.content, str):
                prompt_text += message.content + "\n"
            elif isinstance(message.content, list):
                for item in message.content:
                    if item.type == "text":
                        if item.text:
                            prompt_text += item.text + "\n"
                    elif item.type == "image_url":
                        if item.image_url and item.image_url.url:
                            img_url = item.image_url.url
                            
                            # Handle base64 encoded data urls
                            if img_url.startswith("data:image/"):
                                try:
                                    header, base64_data = img_url.split(";base64,")
                                    image_bytes = base64.b64decode(base64_data)
                                    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                                    pil_images.append(img)
                                    print(f"[INFO] Parsed base64 image ({img.size[0]}x{img.size[1]})")
                                except Exception as base_err:
                                    raise HTTPException(
                                        status_code=400, 
                                        detail=f"Failed to decode base64 image: {base_err}"
                                    )
                            # Handle online HTTP URLs
                            else:
                                try:
                                    print(f"[INFO] Fetching remote image URL: {img_url}")
                                    response = requests.get(img_url, timeout=15)
                                    response.raise_for_status()
                                    img = Image.open(io.BytesIO(response.content)).convert("RGB")
                                    pil_images.append(img)
                                except Exception as url_err:
                                    raise HTTPException(
                                        status_code=400, 
                                        detail=f"Failed to fetch remote image URL: {url_err}"
                                    )
                                    
        prompt_text = prompt_text.strip()
        if not prompt_text:
            raise HTTPException(status_code=400, detail="Empty prompt parsed from request.")
            
        # Automatically prepend <|image|> placeholder if an image is provided but not in the prompt
        if pil_images and "<|image|>" not in prompt_text:
            prompt_text = "<|image|> " + prompt_text
            
    except HTTPException:
        raise
    except Exception as parse_err:
        raise HTTPException(status_code=500, detail=f"Request parsing error: {parse_err}")

    print(f"[INFO] Combined Prompt: '{prompt_text}'")
    print(f"[INFO] Number of Images: {len(pil_images)}")

    # 2. Run model preprocessing
    try:
        if pil_images:
            # Multi-modal input (text + images)
            inputs = processor(text=prompt_text, images=pil_images, return_tensors="pt")
        else:
            # Text-only input
            inputs = processor(text=prompt_text, return_tensors="pt")
            
        # Move tensor coordinates to GPU
        inputs = {k: v.to(model.device) for k, v in inputs.items()}
        
    except Exception as pre_err:
        print(f"[ERROR] Preprocessing failed: {pre_err}")
        raise HTTPException(status_code=500, detail=f"Model preprocessing failed: {pre_err}")

    # 3. Model generation
    try:
        # Determine sampling settings
        do_sample = request.temperature > 0.0
        
        with torch.no_grad():
            output_tokens = model.generate(
                **inputs,
                max_new_tokens=request.max_tokens,
                temperature=request.temperature if do_sample else None,
                do_sample=do_sample,
                use_cache=True
            )
            
        # Extract and decode generated tokens (strip input prompt tokens)
        input_len = inputs["input_ids"].size(1)
        new_tokens = output_tokens[0, input_len:]
        response_text = processor.tokenizer.decode(new_tokens, skip_special_tokens=True)
        
        # Save to global last_output
        global last_output
        last_output = response_text
        
    except Exception as gen_err:
        print(f"[ERROR] Inference generation failed: {gen_err}")
        raise HTTPException(status_code=500, detail=f"Inference execution failed: {gen_err}")

    duration = time.time() - start_time
    print(f"[SUCCESS] Inference complete in {duration:.2f} seconds.")
    
    # 4. Construct OpenAI-compliant response
    return {
        "id": f"chatcmpl-{uuid.uuid4()}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": request.model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": response_text
                },
                "finish_reason": "stop"
            }
        ]
    }

# ------------------------------------------------------------------------------
# Direct /get_output API Endpoints
# ------------------------------------------------------------------------------
class SimpleInferenceRequest(BaseModel):
    prompt: str = Field(..., description="Text prompt for the model")
    image: Optional[str] = Field(None, description="Local path, public HTTP URL, or base64 Data URL of an image")
    temperature: Optional[float] = Field(0.2, description="Inference temperature")
    max_tokens: Optional[int] = Field(500, description="Max new tokens")

@app.get("/get_output")
def get_get_output():
    """
    Returns the latest generated model output from the most recent inference run.
    """
    return {"output": last_output}

@app.post("/get_output")
async def post_get_output(request: SimpleInferenceRequest):
    """
    Simplified inference endpoint. Accepts text and optional image,
    runs model forward pass, updates last_output, and returns raw generated text directly.
    """
    if model is None or processor is None:
        raise HTTPException(status_code=503, detail="Model is still initializing.")

    start_time = time.time()
    pil_images = []
    prompt_text = request.prompt

    if request.image:
        img_url = request.image
        # Handle base64 encoded data urls
        if img_url.startswith("data:image/"):
            try:
                header, base64_data = img_url.split(";base64,")
                image_bytes = base64.b64decode(base64_data)
                img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
                pil_images.append(img)
                print(f"[INFO] Parsed base64 image ({img.size[0]}x{img.size[1]})")
            except Exception as base_err:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Failed to decode base64 image: {base_err}"
                )
        # Handle online HTTP URLs
        elif img_url.startswith("http://") or img_url.startswith("https://"):
            try:
                print(f"[INFO] Fetching remote image URL: {img_url}")
                response = requests.get(img_url, timeout=15)
                response.raise_for_status()
                img = Image.open(io.BytesIO(response.content)).convert("RGB")
                pil_images.append(img)
            except Exception as url_err:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Failed to fetch remote image URL: {url_err}"
                )
        # Handle local files (if they exist inside container)
        else:
            try:
                print(f"[INFO] Loading local image file: {img_url}")
                img = Image.open(img_url).convert("RGB")
                pil_images.append(img)
            except Exception as file_err:
                raise HTTPException(
                    status_code=400, 
                    detail=f"Failed to load image file: {file_err}"
                )

    prompt_text = prompt_text.strip()
    if not prompt_text:
        raise HTTPException(status_code=400, detail="Empty prompt parsed from request.")
        
    # Automatically prepend <|image|> placeholder if an image is provided but not in the prompt
    if pil_images and "<|image|>" not in prompt_text:
        prompt_text = "<|image|> " + prompt_text

    print(f"[INFO] Combined Prompt: '{prompt_text}'")
    print(f"[INFO] Number of Images: {len(pil_images)}")

    # 2. Run model preprocessing
    try:
        if pil_images:
            inputs = processor(text=prompt_text, images=pil_images, return_tensors="pt")
        else:
            inputs = processor(text=prompt_text, return_tensors="pt")
            
        inputs = {k: v.to(model.device) for k, v in inputs.items()}
    except Exception as pre_err:
        print(f"[ERROR] Preprocessing failed: {pre_err}")
        raise HTTPException(status_code=500, detail=f"Model preprocessing failed: {pre_err}")

    # 3. Model generation
    try:
        do_sample = request.temperature > 0.0
        with torch.no_grad():
            output_tokens = model.generate(
                **inputs,
                max_new_tokens=request.max_tokens,
                temperature=request.temperature if do_sample else None,
                do_sample=do_sample,
                use_cache=True
            )
            
        input_len = inputs["input_ids"].size(1)
        new_tokens = output_tokens[0, input_len:]
        response_text = processor.tokenizer.decode(new_tokens, skip_special_tokens=True)
        
        # Save to global last_output
        global last_output
        last_output = response_text
        
    except Exception as gen_err:
        print(f"[ERROR] Inference generation failed: {gen_err}")
        raise HTTPException(status_code=500, detail=f"Inference execution failed: {gen_err}")

    duration = time.time() - start_time
    print(f"[SUCCESS] Inference complete in {duration:.2f} seconds.")
    
    return {"output": response_text}

if __name__ == "__main__":
    import uvicorn
    # Bind to standard Port 30000 internally
    uvicorn.run(app, host="0.0.0.0", port=30000)
