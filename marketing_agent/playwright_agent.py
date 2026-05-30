#!/usr/bin/env python3
# ==============================================================================
# Playwright Vision Agent Client (MolmoWeb-8B powered)
# This script loads a website, captures a screenshot, calls the remote
# MolmoWeb server for coordinate-based web actions, visualizes the action
# on-screen with a pulsing red target, and executes the click in Playwright.
# ==============================================================================

import argparse
import base64
import json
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
    Uses robust regex-based extraction as a fallback for malformed JSON formats.
    """
    print(f"[DEBUG] Raw Assistant Response:\n{text}\n")
    
    # Heuristic 1: Look for JSON blocks inside the text
    json_blocks = re.findall(r"({[^{}]+})", text)
    for block in json_blocks:
        try:
            # Clean up obvious trailing brackets or trailing commas if any
            cleaned_block = block.strip()
            data = json.loads(cleaned_block)
            
            # Case 1: Standard {"action": {"name": "click", "x": 46.0, "y": 9.2}}
            if "action" in data and isinstance(data["action"], dict):
                act = data["action"]
                x = act.get("x")
                y = act.get("y")
                if x is not None and y is not None:
                    return float(x), float(y), act.get("name", "click")
                    
            # Case 2: Direct {"x": 46.0, "y": 9.2, "name": "click"}
            if "x" in data and "y" in data:
                return float(data["x"]), float(data["y"]), data.get("name", "click")
        except Exception:
            pass

    # Heuristic 2: Heuristically extract floats from the "action" block when keys are unquoted or malformed
    # E.g., "action": {"42.8, "95.8", "left", ...} or {"44.3, "y": "9.5"}
    action_match = re.search(r'"action"\s*:\s*\{([^}]+)\}', text)
    if action_match:
        action_content = action_match.group(1)
        # Find all numbers (floats/ints) in this action block
        numbers = [float(n) for n in re.findall(r"[-+]?\d*\.\d+|\d+", action_content)]
        if len(numbers) >= 2:
            print(f"[INFO] Parsed malformed action block using Heuristic 2: {numbers}")
            return numbers[0], numbers[1], "click"

    # Heuristic 3: Absolute fallback - find first two floating point or integer coordinates in the whole text
    # E.g., if the model outputs something like "point at 44.3, 9.5" or {"name": "click", "44.3, "y": "9.5"}
    numbers = [float(n) for n in re.findall(r"[-+]?\d*\.\d+|\d+", text)]
    
    # Filter numbers that make sense for coordinate percentages (0 to 100)
    valid_coords = [n for n in numbers if 0.0 <= n <= 100.0]
    if len(valid_coords) >= 2:
        print(f"[INFO] Parsed coordinates using absolute fallback: {valid_coords[:2]}")
        return valid_coords[0], valid_coords[1], "click"

    raise ValueError("Failed to parse valid numerical coordinates (x, y) from response.")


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


def run_agent(url, prompt, mode, host, port, type_text=None, persistent=False, setup=False):
    """
    Main agent execution function managing Playwright and the server feedback loop.
    """
    print("=" * 70)
    print("       P L A Y W R I G H T   M O L M O   V I S I O N   A G E N T      ")
    print("=" * 70)
    print(f"Target URL:  {url}")
    print(f"Task Prompt: {prompt}")
    print(f"Browser:     {'HEADED (Visual Streaming)' if mode == 'head' else 'HEADLESS (Silent)'}")
    print(f"Molmo Host:  {host}:{port}")
    print("-" * 70)

    # Use standard 1280x800 viewport size to ensure consistent coordinate mapping
    view_width = 1280
    view_height = 800

    with sync_playwright() as p:
        # 1. Launch Browser (Persistent or Clean Context)
        headless_flag = (mode == "headless")
        user_profile_dir = "./instagram_profile" if persistent else None
        
        if persistent:
            print(f"[INFO] Launching Chromium with persistent profile: {user_profile_dir}...")
            context = p.chromium.launch_persistent_context(
                user_data_dir=user_profile_dir,
                headless=headless_flag,
                viewport={"width": view_width, "height": view_height},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                args=["--start-maximized"] if not headless_flag else []
            )
            browser = None
            page = context.pages[0] if context.pages else context.new_page()
        else:
            print("[INFO] Launching standard clean Chromium browser...")
            browser = p.chromium.launch(
                headless=headless_flag,
                args=["--start-maximized"] if not headless_flag else []
            )
            context = browser.new_context(
                viewport={"width": view_width, "height": view_height},
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            )
            page = context.new_page()

        # 2. Navigate and Load
        print(f"[INFO] Navigating to: {url}...")
        page.goto(url, wait_until="load")
        
        # Inject standard delay to ensure elements finish rendering or logging in
        time.sleep(3)
        print("[SUCCESS] Page loaded successfully.")
        
        # If manual setup is requested, pause and wait for the user
        if setup:
            print("\n" + "*" * 70)
            print(" [SETUP MODE ACTIVE] Please log in manually in the browser window now!")
            print(" Once you are finished logging in, PRESS ENTER in this terminal to save session")
            print(" and exit.")
            print("*" * 70 + "\n")
            input("Press Enter here when finished logging in...")
            context.close()
            if browser:
                browser.close()
            print("[SUCCESS] Session setup complete! Browser closed.")
            return

        # 3. Capture Screenshot
        print("[INFO] Capturing viewport screenshot...")
        screenshot_bytes = page.screenshot(type="png")
        base64_image = base64.b64encode(screenshot_bytes).decode("utf-8")

        # 4. Request Model action
        response_text = query_molmo_server(
            host=host,
            port=port,
            prompt=prompt,
            base64_image=base64_image
        )

        # 5. Extract Action Coordinates
        try:
            x_pct, y_pct, action_name = parse_action_response(response_text)
            print(f"[SUCCESS] Target coordinates resolved: X={x_pct}%, Y={y_pct}%, Action={action_name}")
        except Exception as e:
            print(f"[FATAL] Coordinate parsing failed: {e}")
            browser.close()
            sys.exit(1)

        # Convert percentages to actual pixel values relative to the viewport
        pixel_x = int((x_pct / 100.0) * view_width)
        pixel_y = int((y_pct / 100.0) * view_height)
        
        print(f"[INFO] Mapped pixels: X={pixel_x}px, Y={pixel_y}px on a {view_width}x{view_height} screen.")

        # 6. Premium Visual Wow Factor: Inject glowing/pulsing target ring at coords
        if mode == "head":
            print("[INFO] Injecting visual target overlay onto webpage...")
            page.evaluate(f"""
                (function() {{
                    // Create main outer ring element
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
                    ring.style.transition = 'transform 0.4s ease-out-in';
                    document.body.appendChild(ring);

                    // Create inner core dot
                    const dot = document.createElement('div');
                    dot.style.position = 'absolute';
                    dot.style.left = '12px';
                    dot.style.top = '12px';
                    dot.style.width = '10px';
                    dot.style.height = '10px';
                    dot.style.borderRadius = '50%';
                    dot.style.backgroundColor = '#ff3b30';
                    ring.appendChild(dot);

                    // Continuous pulse scale animation
                    let large = false;
                    setInterval(() => {{
                        large = !large;
                        ring.style.transform = large ? 'scale(1.3)' : 'scale(1.0)';
                    }}, 400);
                }})();
            """)
            print("[INFO] Target displayed on browser screen. Pausing 2.5 seconds so you can watch!")
            time.sleep(2.5)

        # 7. Action Execution
        print(f"[ACTION] Performing mouse hover and '{action_name}' action at ({pixel_x}, {pixel_y})...")
        page.mouse.move(pixel_x, pixel_y)
        
        page.mouse.click(pixel_x, pixel_y)
        print("[SUCCESS] Click event triggered.")

        # Optional typing simulation on the active focused element
        if type_text:
            print(f"[ACTION] Typing text: '{type_text}' into focused element...")
            time.sleep(1.0)
            page.keyboard.type(type_text)
            time.sleep(0.8)
            
            # Dismiss autocomplete popup dropdowns (like on Hugging Face) before pressing Enter
            print("[ACTION] Dismissing autocomplete popups with 'Escape' key...")
            page.keyboard.press("Escape")
            time.sleep(0.5)
            
            page.keyboard.press("Enter")
            print("[SUCCESS] Text typed, dropdown dismissed, and Enter key pressed.")

        # Let the action's effect render on page (e.g. drop down menu, input focus cursor, or navigation)
        time.sleep(4.0)

        # Clean visual indicator overlay in headed mode
        if mode == "head":
            page.evaluate("""
                const target = document.getElementById('molmo-visual-target');
                if (target) target.remove();
            """)

        print("[SUCCESS] Task execution step completed successfully.")
        print("=" * 70)
        browser.close()


def main():
    parser = argparse.ArgumentParser(
        description="Run a one-step Playwright agent powered by the live MolmoWeb-8B model."
    )
    parser.add_argument(
        "url", 
        type=str, 
        help="The target URL to open (e.g. 'https://huggingface.co/models')"
    )
    parser.add_argument(
        "--prompt", 
        type=str, 
        default="Point to the search bar.",
        help="Prompt instruct targeting the visual layout (e.g. 'Point to the search bar')"
    )
    parser.add_argument(
        "--mode", 
        type=str, 
        choices=["head", "headless"], 
        default="head",
        help="Browser mode: 'head' (visible headed Chromium browser) or 'headless' (silent)"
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
        "--type", 
        type=str, 
        default=None,
        help="Optional text string to type into the focused element after clicking"
    )
    parser.add_argument(
        "--persistent", 
        action="store_true",
        help="Use a persistent local Chrome user profile directory (./instagram_profile)"
    )
    parser.add_argument(
        "--setup", 
        action="store_true",
        help="Run setup mode (opens browser to log in manually and save the session)"
    )

    args = parser.parse_args()

    run_agent(
        url=args.url,
        prompt=args.prompt,
        mode=args.mode,
        host=args.host,
        port=args.port,
        type_text=args.type,
        persistent=args.persistent,
        setup=args.setup
    )


if __name__ == "__main__":
    main()
