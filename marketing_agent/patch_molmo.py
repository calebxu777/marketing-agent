#!/usr/bin/env python3
# ==============================================================================
# SGLang MolmoWeb-8B Processor Patcher
# This script downloads the custom processor code from Hugging Face
# and patches the 'processing_molmo2.py' file to pop all unexpected 
# kwargs (like 'image_use_col_tokens') before calling transformers' 
# rigid base class.
# ==============================================================================

import glob
import os
import sys

def main():
    print("=" * 60)
    print("      M O L M O W E B  -  8 B   P R O C E S S O R   P A T C H E R     ")
    print("=" * 60)

    try:
        from transformers import AutoProcessor
    except ImportError as e:
        print(f"[ERROR] Import failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # 1. Trigger the download of the custom processor code.
    # This will download the file processing_molmo2.py to the HF cache directory.
    print("[INFO] Attempting to pre-download MolmoWeb-8B processor config...")
    try:
        AutoProcessor.from_pretrained("allenai/MolmoWeb-8B", trust_remote_code=True)
        print("[SUCCESS] Processor loaded successfully without errors!")
    except TypeError as e:
        print(f"[INFO] Caught expected TypeError during download: {e}")
        print("[INFO] Initiating patch process...")
    except Exception as e:
        print(f"[WARNING] Other error occurred during download (continuing anyway): {e}")

    # 2. Search for the downloaded custom file in both host (~/) and root (/root) HF cache directories.
    paths = [
        os.path.expanduser("~/.cache/huggingface/modules/transformers_modules/allenai/MolmoWeb*/*/processing_molmo2.py"),
        "/root/.cache/huggingface/modules/transformers_modules/allenai/MolmoWeb*/*/processing_molmo2.py"
    ]
    
    files = []
    for path in paths:
        files.extend(glob.glob(path))

    # De-duplicate files
    files = list(set(files))

    if not files:
        print("[ERROR] Could not find any cached 'processing_molmo2.py' files to patch.")
        print("[TIP] Ensure the container is connected to the internet and can download from Hugging Face.")
        sys.exit(1)

    print(f"[INFO] Found {len(files)} file(s) to patch.")

    # 3. Apply the patch to each found file
    patched_any = False
    for filepath in files:
        print(f"[INFO] Reading {filepath}...")
        with open(filepath, "r") as f:
            content = f.read()

        target = """        super().__init__(
            image_processor,
            video_processor,
            tokenizer,
            chat_template=chat_template,
            image_use_col_tokens=image_use_col_tokens,
            use_single_crop_col_tokens=use_single_crop_col_tokens,
            use_single_crop_start_token=use_single_crop_start_token,
            video_use_col_tokens=video_use_col_tokens,
            use_frame_special_tokens=use_frame_special_tokens,
        )"""
        
        patch = """        # Patch: bypass base class rigid keyword validation in older transformers
        super().__init__(
            image_processor,
            video_processor,
            tokenizer,
        )
        self.chat_template = chat_template
        self.image_use_col_tokens = image_use_col_tokens
        self.use_single_crop_col_tokens = use_single_crop_col_tokens
        self.use_single_crop_start_token = use_single_crop_start_token
        self.video_use_col_tokens = video_use_col_tokens
        self.use_frame_special_tokens = use_frame_special_tokens"""

        if patch in content:
            print(f"[SUCCESS] {filepath} is already patched.")
            patched_any = True
            continue

        if target in content:
            print(f"[INFO] Applying keyword argument bypass patch to {filepath}...")
            content = content.replace(target, patch)
            
            with open(filepath, "w") as f:
                f.write(content)
            
            print(f"[SUCCESS] Successfully patched {filepath}!")
            patched_any = True
        else:
            print(f"[WARNING] Target initialization block not found in {filepath}.")

    if patched_any:
        print("\n" + "=" * 60)
        print("[SUCCESS] Patch application complete! SGLang is ready to serve.")
        print("=" * 60 + "\n")
    else:
        print("[ERROR] No files were successfully patched.")
        sys.exit(1)

if __name__ == "__main__":
    main()
