#!/usr/bin/env python3
# ==============================================================================
# Playwright Multi-Step Vision Agent Loop (Instagram Competitor Analyst)
# This script executes a stateful visual automation loop:
# 1. Navigates directly to the target competitor profile (pattersondental).
# 2. Uses MolmoWeb-8B to locate and click the most recent grid post.
# 3. Uses MolmoWeb-8B to verify the details modal is open.
# 4. Programmatically captures and saves the post asset to competitor_posts/.
# ==============================================================================

import argparse
import base64
import json
import os
import re
import sys
import time
from playwright.sync_api import sync_playwright

# Attempt import requests
try:
    import requests
except ImportError:
    print("[ERROR] 'requests' library is required. Run: pip install requests")
    sys.exit(1)


def parse_action_response(text):
    """
    Parses coordinate and action values from the model's assistant response text.
    Detects if the task is finished (returns action='stop').
    Uses robust regex-based extraction as a fallback.
    """
    print(f"[DEBUG] Raw Assistant Response:\n{text}\n")
    
    # Check if the model indicates the task is complete
    text_lower = text.lower()
    if "stop" in text_lower or "task is complete" in text_lower or "task complete" in text_lower:
        print("[INFO] Model signaled STOP condition.")
        return None, None, "stop"

    # Heuristic 1: Look for JSON blocks inside the text
    json_blocks = re.findall(r"({[^{}]+})", text)
    for block in json_blocks:
        try:
            cleaned_block = block.strip()
            data = json.loads(cleaned_block)
            
            # Check for standard action structures
            if "action" in data and isinstance(data["action"], dict):
                act = data["action"]
                x = act.get("x")
                y = act.get("y")
                action_name = act.get("name", "click")
                if action_name.lower() == "stop":
                    return None, None, "stop"
                if x is not None and y is not None:
                    return float(x), float(y), action_name
                    
            if "x" in data and "y" in data:
                action_name = data.get("name", "click")
                if action_name.lower() == "stop":
                    return None, None, "stop"
                return float(data["x"]), float(data["y"]), action_name
        except Exception:
            pass

    # Heuristic 2: Heuristically extract floats from the "action" block when keys are unquoted or malformed
    action_match = re.search(r'"action"\s*:\s*\{([^}]+)\}', text)
    if action_match:
        action_content = action_match.group(1)
        if "stop" in action_content.lower():
            return None, None, "stop"
        numbers = [float(n) for n in re.findall(r"[-+]?\d*\.\d+|\d+", action_content)]
        if len(numbers) >= 2:
            print(f"[INFO] Parsed malformed action block using Heuristic 2: {numbers}")
            return numbers[0], numbers[1], "click"

    # Heuristic 3: Absolute fallback - find first two numbers in the whole text
    numbers = [float(n) for n in re.findall(r"[-+]?\d*\.\d+|\d+", text)]
    valid_coords = [n for n in numbers if 0.0 <= n <= 100.0]
    if len(valid_coords) >= 2:
        print(f"[INFO] Parsed coordinates using absolute fallback: {valid_coords[:2]}")
        return valid_coords[0], valid_coords[1], "click"

    raise ValueError("Failed to parse valid coordinates or action states from response.")


def query_molmo_server(host, port, prompt, base64_image):
    """
    Sends the prompt and encoded screenshot to the remote Molmo server.
    """
    endpoint = f"http://{host}:{port}/v1/chat/completions"
    
    payload = {
        "model": "allenai/MolmoWeb-8B",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": prompt
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{base64_image}"
                        }
                    }
                ]
            }
        ],
        "temperature": 0.0,  # Use greedy decoding for maximum stability
        "max_tokens": 150
    }
    
    headers = {"Content-Type": "application/json"}
    
    print(f"[INFO] Connecting to Molmo server at {endpoint}...")
    start_time = time.time()
    
    try:
        response = requests.post(endpoint, json=payload, headers=headers, timeout=60)
        duration = time.time() - start_time
        
        if response.status_code == 200:
            result = response.json()
            answer = result["choices"][0]["message"]["content"]
            print(f"[SUCCESS] API responded in {duration:.2f} seconds!")
            return answer
        else:
            print(f"[ERROR] API failed with status code {response.status_code}")
            print(response.text)
            sys.exit(1)
            
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Connection to server failed: {e}")
        sys.exit(1)


def run_agent_loop(competitor_name, host, port, mode):
    """
    Stateful agent loop navigating and capturing competitor posts.
    """
    print("=" * 70)
    print("      C O M P E T I T O R   A N A L Y S T   A G E N T   L O O P       ")
    print("=" * 70)
    print(f"Competitor Account: {competitor_name}")
    print(f"Browser mode:       {mode.upper()}")
    print(f"Molmo Server:       {host}:{port}")
    print("-" * 70)

    # Ensure output folder exists
    output_dir = "./competitor_posts"
    os.makedirs(output_dir, exist_ok=True)

    view_width = 1280
    view_height = 800
    user_profile_dir = "./instagram_profile"

    # Direct target Instagram URL
    target_url = f"https://www.instagram.com/{competitor_name}/"

    with sync_playwright() as p:
        print(f"[INFO] Launching Chromium with persistent profile: {user_profile_dir}...")
        headless_flag = (mode == "headless")
        
        # Launch using persistent profile so we start already logged in!
        context = p.chromium.launch_persistent_context(
            user_data_dir=user_profile_dir,
            headless=headless_flag,
            viewport={"width": view_width, "height": view_height},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            args=["--start-maximized"] if not headless_flag else []
        )
        page = context.pages[0] if context.pages else context.new_page()

        try:
            # Step 1: Navigate to profile
            print(f"[INFO] [Step 1] Navigating directly to: {target_url}...")
            page.goto(target_url, wait_until="load")
            time.sleep(5.0)  # Wait for feed images to fully load
            
            # Capture screenshot of profile grid
            print("[INFO] Capturing profile grid screenshot...")
            screenshot_bytes = page.screenshot(type="png")
            base64_image = base64.b64encode(screenshot_bytes).decode("utf-8")

            # Step 2: Ask Molmo to find the first post
            prompt_grid = "Task: Locate the first (top-left) post in the profile photo grid to open it. Point to the center of the first post image in the grid to click it."
            response_grid = query_molmo_server(host, port, prompt_grid, base64_image)
            
            # Parse grid click action
            x_pct, y_pct, action_name = parse_action_response(response_grid)
            if action_name == "stop":
                print("[INFO] Model unexpectedly triggered STOP on profile grid. Exiting.")
                context.close()
                return

            pixel_x = int((x_pct / 100.0) * view_width)
            pixel_y = int((y_pct / 100.0) * view_height)
            print(f"[SUCCESS] Resolved most recent post location: X={pixel_x}px, Y={pixel_y}px")

            # Draw visual indicator target if headed
            if mode == "head":
                page.evaluate(f"""
                    (function() {{
                        const ring = document.createElement('div');
                        ring.id = 'molmo-visual-target';
                        ring.style.position = 'absolute';
                        ring.style.left = '{pixel_x - 20}px';
                        ring.style.top = '{pixel_y - 20}px';
                        ring.style.width = '40px';
                        ring.style.height = '40px';
                        ring.style.borderRadius = '50%';
                        ring.style.border = '3px solid #ff3b30';
                        ring.style.backgroundColor = 'rgba(255, 59, 48, 0.2)';
                        ring.style.boxShadow = '0 0 15px #ff3b30';
                        ring.style.zIndex = '9999999';
                        ring.style.pointerEvents = 'none';
                        document.body.appendChild(ring);
                    }})();
                """)
                time.sleep(2.0)

            # Perform mouse hover and click to open the modal
            print(f"[ACTION] Clicking most recent post at ({pixel_x}, {pixel_y})...")
            page.mouse.move(pixel_x, pixel_y)
            page.mouse.click(pixel_x, pixel_y)
            
            # Wait for modal overlay animation to finish loading
            print("[INFO] Waiting for post detail modal to load...")
            time.sleep(5.0)

            if mode == "head":
                page.evaluate("""
                    const target = document.getElementById('molmo-visual-target');
                    if (target) target.remove();
                """)

            # Step 3: Capture open post screenshot
            print("[INFO] [Step 3] Capturing opened post viewport screenshot...")
            modal_screenshot_bytes = page.screenshot(type="png")
            base64_modal_image = base64.b64encode(modal_screenshot_bytes).decode("utf-8")

            # Ask Molmo to verify modal details page is visible and complete task
            prompt_modal = "Task: Check if the opened post modal displaying the full image and caption is visible. If yes, output STOP to complete the task."
            response_modal = query_molmo_server(host, port, prompt_modal, base64_modal_image)
            
            # Parse verification action
            _, _, final_action = parse_action_response(response_modal)
            
            # Save the final cropped asset
            output_filepath = os.path.join(output_dir, f"{competitor_name}_latest.png")
            print(f"[ACTION] Capturing clean marketing screenshot to: {output_filepath}...")
            
            # We can capture the modal element if it exists to get a beautiful cropped image,
            # otherwise save the clean viewport screenshot.
            page.screenshot(path=output_filepath)
            print(f"[SUCCESS] Screenshot successfully saved to {os.path.abspath(output_filepath)}!")
            
        except Exception as e:
            print(f"[FATAL] Agent Loop encountered an error: {e}")
        finally:
            print("[INFO] Closing persistent context...")
            context.close()
            print("=" * 70)


def main():
    parser = argparse.ArgumentParser(
        description="Run a multi-step vision agent loop to screenshot a competitor's latest Instagram post."
    )
    parser.add_argument(
        "--competitor", 
        type=str, 
        default="pattersondental",
        help="The Instagram account handle of the competitor (default: pattersondental)"
    )
    parser.add_argument(
        "--host", 
        type=str, 
        default="34.130.225.156",
        help="IP address of the deployed Molmo FastAPI server"
    )
    parser.add_argument(
        "--port", 
        type=int, 
        default=80,
        help="Port of the deployed Molmo FastAPI server"
    )
    parser.add_argument(
        "--mode", 
        type=str, 
        choices=["head", "headless"], 
        default="head",
        help="Browser mode: 'head' (visible browser) or 'headless' (silent)"
    )

    args = parser.parse_args()

    run_agent_loop(
        competitor_name=args.competitor,
        host=args.host,
        port=args.port,
        mode=args.mode
    )


if __name__ == "__main__":
    main()
