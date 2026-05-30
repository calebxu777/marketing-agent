#!/usr/bin/env python3
# ==============================================================================
# Instagram Competitor Scraper (Playwright-powered Automated Loop)
# This script automates:
# 1. Logging in using test credentials (with persistent sessions).
# 2. Programmatically dismissing post-login modal screens (Save Info & Notifications).
# 3. Navigating to the pattersondental profile.
# 4. Sequentially opening the top 3 posts, screenshotting them, and closing them.
# ==============================================================================

import argparse
import os
import sys
import time
from playwright.sync_api import sync_playwright

# Competitor Credentials
EMAIL = "winnerxu777@gmail.com"
PASSWORD = "woshiXjl1."


def dismiss_popups(page):
    """
    Scans the page and programmatically dismisses standard post-login dialogs
    like "Save Your Info" and "Turn on Notifications" by clicking 'Not Now'.
    """
    print("[INFO] Scanning for post-login overlay popups...")
    time.sleep(3.0)
    
    # Text strings Instagram commonly uses for dismissing prompts
    dismiss_targets = ["Not now", "Not Now"]
    
    for text in dismiss_targets:
        try:
            # Check standard button role
            btn = page.get_by_role("button", name=text)
            if btn.is_visible(timeout=3000):
                btn.click()
                print(f"[SUCCESS] Programmatically dismissed popup button: '{text}'")
                time.sleep(3.0)
                continue
                
            # Fallback text locator
            btn_text = page.locator(f'button:has-text("{text}")')
            if btn_text.is_visible(timeout=2000):
                btn_text.click()
                print(f"[SUCCESS] Dismissed popup using text fallback: '{text}'")
                time.sleep(3.0)
                continue
                
            # Role button div selector
            btn_div = page.locator(f'div[role="button"]:has-text("{text}")')
            if btn_div.is_visible(timeout=2000):
                btn_div.click()
                print(f"[SUCCESS] Dismissed popup using div role fallback: '{text}'")
                time.sleep(3.0)
                continue
        except Exception as e:
            pass


def execute_login(page):
    """
    Navigates to the Instagram login page and executes automated auth.
    """
    print("[INFO] Navigating to Instagram Login...")
    page.goto("https://www.instagram.com/accounts/login/", wait_until="load")
    time.sleep(4.0)
    
    # Type Credentials
    print("[INFO] Typing username and password...")
    page.locator('input[name="username"]').fill(EMAIL)
    time.sleep(1.0)
    page.locator('input[name="password"]').fill(PASSWORD)
    time.sleep(1.0)
    
    # Trigger login submission
    print("[ACTION] Submitting login form...")
    page.locator('button[type="submit"]').click()
    
    # Wait for post-login navigation to complete
    print("[INFO] Waiting for authentication redirects...")
    page.wait_for_url("https://www.instagram.com/**", timeout=15000)
    time.sleep(5.0)
    print("[SUCCESS] Logged in successfully!")


def scroll_to_load_posts(page, selector, target_count):
    """
    Scrolls the page down repeatedly to lazy-load older historical posts
    until at least `target_count` post elements are loaded, or we hit the end of the feed.
    """
    print(f"[INFO] Initializing dynamic scrolling loader for target count: {target_count}...")
    
    last_height = page.evaluate("document.body.scrollHeight")
    no_change_count = 0
    
    while True:
        posts = page.locator(selector)
        current_count = posts.count()
        print(f"[INFO] Current loaded posts count: {current_count}/{target_count}")
        
        if current_count >= target_count:
            print(f"[SUCCESS] Loaded sufficient posts: {current_count} matches.")
            return
            
        # Scroll page down
        page.keyboard.press("PageDown")
        time.sleep(2.0)
        
        new_height = page.evaluate("document.body.scrollHeight")
        if new_height == last_height:
            no_change_count += 1
            if no_change_count >= 3:
                # Reached the absolute bottom of the feed
                print("[INFO] Reached the end of the Instagram feed. Stopping scroll.")
                return
        else:
            no_change_count = 0
            last_height = new_height


def run_scraper(competitor_name, mode, target_count=3):
    """
    Runs the full end-to-end scraper process.
    """
    print("=" * 70)
    # Visual Header for Premium Aesthetic
    print("    I N S T A G R A M   C O M P E T I T O R   P O S T   S C R A P E R   ")
    print("=" * 70)
    print(f"Competitor Account: {competitor_name}")
    print(f"Browser Visibility: {'HEADED' if mode == 'head' else 'HEADLESS'}")
    print("-" * 70)

    # Ensure directories are structured
    output_dir = "./competitor_posts"
    user_profile_dir = "./instagram_profile"
    os.makedirs(output_dir, exist_ok=True)

    view_width = 1280
    view_height = 800

    with sync_playwright() as p:
        headless_flag = (mode == "headless")
        print(f"[INFO] Initializing persistent Chromium session in '{user_profile_dir}'...")
        
        # Load local profile to preserve cached session
        context = p.chromium.launch_persistent_context(
            user_data_dir=user_profile_dir,
            headless=headless_flag,
            viewport={"width": view_width, "height": view_height},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            args=["--start-maximized"] if not headless_flag else []
        )
        page = context.pages[0] if context.pages else context.new_page()

        try:
            # 1. Navigation & Authentication Check
            print("[INFO] Accessing Instagram homepage...")
            page.goto("https://www.instagram.com/", wait_until="load")
            time.sleep(4.0)

            # Check if login fields are visible to determine if we need to log in
            login_field = page.locator('input[name="username"]')
            if login_field.is_visible(timeout=3000):
                print("[INFO] No active session found. Initiating automated login...")
                execute_login(page)
                # Dismiss initial modal blockers
                dismiss_popups(page)
                dismiss_popups(page)
            else:
                print("[SUCCESS] Active authenticated session detected! Skipping login steps.")

            # 2. Competitor Navigation
            target_url = f"https://www.instagram.com/{competitor_name}/"
            print(f"[INFO] Navigating directly to competitor profile: {target_url}...")
            page.goto(target_url, wait_until="load")
            time.sleep(5.0)

            # Check for generic warning popups on page load
            dismiss_popups(page)

            # 3. Post Selection & Capturing Loop
            # Try multiple selectors for maximum robustness across responsive layout shifts
            post_selectors = [
                'a[href*="/p/"]',
                'div._aabd a',
                'article a[href^="/p/"]',
                'a[href^="/p/"]'
            ]
            
            posts = None
            total_found = 0
            resolved_selector = None
            for sel in post_selectors:
                try:
                    print(f"[INFO] Trying post selector: '{sel}'...")
                    page.locator(sel).first.wait_for(timeout=4000)
                    posts = page.locator(sel)
                    total_found = posts.count()
                    if total_found > 0:
                        print(f"[SUCCESS] Matches found with selector '{sel}': {total_found}")
                        resolved_selector = sel
                        break
                except Exception:
                    pass
            
            if total_found == 0 or posts is None or resolved_selector is None:
                raise ValueError("No post elements could be located on the page using any known selectors.")

            # Trigger infinite scroll loader if we need more posts than currently visible
            if total_found < target_count:
                scroll_to_load_posts(page, resolved_selector, target_count)
                # Re-evaluate final post selectors and count
                posts = page.locator(resolved_selector)
                total_found = posts.count()

            # Run iterations on the target count
            num_posts_to_scrape = min(total_found, target_count)
            for i in range(num_posts_to_scrape):
                print(f"\n[ACTION] [Scraping Post {i+1} of {num_posts_to_scrape}]")
                target_post = posts.nth(i)
                
                # Highlight and Click the target grid item
                target_post.scroll_into_view_if_needed()
                time.sleep(1.0)
                
                print(f"[INFO] Clicking post {i+1} in grid...")
                target_post.click()
                
                # Wait for overlay modal to render high-res contents
                time.sleep(4.0)
                
                # Capture and Save the detailed screenshot of the modal
                output_filename = f"post_{i+1}.png"
                output_filepath = os.path.join(output_dir, output_filename)
                print(f"[INFO] Saving screenshot asset to: {output_filepath}")
                page.screenshot(path=output_filepath)
                print(f"[SUCCESS] Post {i+1} captured!")
                
                # Dismiss modal overlay using Escape keyboard command
                print("[ACTION] Closing post modal details view using 'Escape'...")
                page.keyboard.press("Escape")
                time.sleep(2.0)

            print("\n" + "=" * 70)
            print("[SUCCESS] Automated Instagram Scraper finished successfully!")
            print(f"[SUCCESS] Target assets saved in: {os.path.abspath(output_dir)}")
            print("=" * 70)

        except Exception as err:
            print(f"\n[FATAL] Scraper execution aborted: {err}")
            # Take a failure screenshot for diagnostic debugging
            try:
                fail_path = os.path.join(output_dir, "failure_diagnostic.png")
                page.screenshot(path=fail_path)
                print(f"[INFO] Diagnostic error screenshot saved to: {fail_path}")
            except Exception:
                pass
        finally:
            print("[INFO] Shutting down browser context...")
            context.close()


def main():
    parser = argparse.ArgumentParser(
        description="Scrape competitor posts from Instagram automatically with dynamic scrolling."
    )
    parser.add_argument(
        "--competitor", 
        type=str, 
        default="pattersondental",
        help="Instagram handle of target competitor (default: pattersondental)"
    )
    parser.add_argument(
        "--mode", 
        type=str, 
        choices=["head", "headless"], 
        default="head",
        help="Browser mode: 'head' (visible headed window) or 'headless' (silent)"
    )
    parser.add_argument(
        "--count", 
        type=int, 
        default=3,
        help="Number of competitor posts to harvest (default: 3)"
    )

    args = parser.parse_args()

    run_scraper(
        competitor_name=args.competitor,
        mode=args.mode,
        target_count=args.count
    )


if __name__ == "__main__":
    main()
