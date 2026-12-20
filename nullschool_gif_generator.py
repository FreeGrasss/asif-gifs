#!/usr/bin/env python3
"""
Nullschool GIF Generator
========================================================================
- Full English UI with interactive menus.
- INSTANT SELECTION for short menus.
- Requires ENTER only for the 14-option Overlay menu & Custom Date inputs.
- Supports historical, future, combined, and custom date ranges (DD-MM-YYYY).
- Hardcoded Settings: Super Fast connection speed (1s), Medium output size (780x480).
- Includes all requested standard presets and fully custom settings.
- Wind Lines Toggle: Available only in Custom Settings to keep presets quick.
- GIF Playback Speed: Available in Custom Settings (100ms, 150ms, 200ms).
- Smart Auto-Corrector: Fixes invalid overlay/height combinations automatically.
- Dynamic Naming: Matches Earth Nullschool's exact text overlay formats.
- Clean Filenames: ISO Dates (YYYY-MM-DD) for perfect alphabetical folder sorting.
- Custom Crop: Trims left (80px), right (160px), and bottom (80px).
- Adjusted Layout: Settings and Timestamp shifted slightly closer to the bottom.
- Smart End Pause: The last frame pauses for 1200ms.
- ORIGINAL SIGNATURE RESTORED: Includes FreeGrass signature with original styling.
"""

import os
import sys
import time
from datetime import datetime, timedelta

try:
    from playwright.sync_api import sync_playwright
    from PIL import Image
except ImportError:
    print("=" * 60)
    print("INSTALLATION REQUIRED")
    print("=" * 60)
    print("Please open your terminal and run this command:")
    print("  python -m pip install playwright Pillow")
    print("=" * 60)
    sys.exit(1)

# ==========================================
# CROSS-PLATFORM SINGLE KEYPRESS READER
# ==========================================
try:
    import msvcrt
    def get_single_keypress():
        return msvcrt.getch().decode('utf-8', 'ignore').lower()
except ImportError:
    import tty
    import termios
    def get_single_keypress():
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(sys.stdin.fileno())
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        if ch == '\x03': # Handle ctrl+c
            sys.exit(1)
        return ch.lower()

def get_menu_choice_instant(prompt_text, valid_choices):
    """Waits for a single valid character keypress (NO ENTER REQUIRED)."""
    print(prompt_text, end='', flush=True)
    while True:
        choice = get_single_keypress()
        if choice in valid_choices:
            print(choice) # Echo the choice to the screen
            return choice

def get_menu_choice_enter(prompt_text, max_choice):
    """Standard input that REQUIRES ENTER (used for >9 options)."""
    while True:
        try:
            choice = int(input(prompt_text).strip())
            if 1 <= choice <= max_choice:
                return choice
            else:
                print(f"  -> Please select a number between 1 and {max_choice}.")
        except ValueError:
            print(f"  -> Invalid input. Please enter a number.")

def main():
    print("=" * 60)
    print("  NULLSCHOOL GIF GENERATOR")
    print("=" * 60)
    print()

    # ==========================================
    # MENU 1: TIMEFRAME
    # ==========================================
    print("=== 1. SELECT TIMEFRAME ===")
    print("  1. Next 5 days")
    print("  2. Next 5 days + Last 2 Days")
    print("  3. Next 5 days + Last 5 Days")
    print("  4. Last Week")
    print("  5. Last Month")
    print("  6. Custom Date Range (Enter specific DD-MM-YYYY dates)")
    print()
    tf_choice = get_menu_choice_instant("Enter your choice (1-6): ", ['1', '2', '3', '4', '5', '6'])

    custom_start_date = None
    if tf_choice == '1':
        tf_name = "Next_5_Days"
        start_offset = 0
        total_duration = 116
    elif tf_choice == '2':
        tf_name = "Next_5_Days_plus_Last_2_Days"
        start_offset = -48
        total_duration = 162
    elif tf_choice == '3':
        tf_name = "Next_5_Days_plus_Last_5_Days"
        start_offset = -120
        total_duration = 236
    elif tf_choice == '4':
        tf_name = "Last_Week"
        start_offset = -168
        total_duration = 168
    elif tf_choice == '5':
        tf_name = "Last_Month"
        start_offset = -720
        total_duration = 720
    elif tf_choice == '6':
        tf_name = "Custom_Date_Range"
        print("\n--- CUSTOM DATE RANGE CONFIGURATION ---")
        while True:
            try:
                start_str = input("Enter start date (DD-MM-YYYY, e.g., 01-08-2012): ").strip()
                custom_start_date = datetime.strptime(start_str, "%d-%m-%Y")
                break
            except ValueError:
                print("  -> Invalid format. Please use DD-MM-YYYY (e.g., 01-08-2012).")
        while True:
            try:
                end_str = input("Enter end date (DD-MM-YYYY, e.g., 10-08-2012): ").strip()
                end_date_obj = datetime.strptime(end_str, "%d-%m-%Y")
                if end_date_obj >= custom_start_date:
                    delta_days = (end_date_obj - custom_start_date).days
                    total_duration = (delta_days + 1) * 24
                    break
                print("  -> End date must be equal to or after start date.")
            except ValueError:
                print("  -> Invalid format. Please use DD-MM-YYYY (e.g., 10-08-2012).")

    print("\n" + "=" * 60 + "\n")

    # ==========================================
    # MENU 2: SETTINGS (QUICK OR CUSTOM)
    # ==========================================
    print("=== 2. SELECT SETTINGS ===")
    print("-- Quick Standard Settings (Defaults to Surface & 2-Hour Steps) --")
    print("  1. Wind @ Surface (Colored Speed Map)")
    print("  2. Wind + Temperature @ Surface")
    print("  3. Wind + Total Precipitable Water (TPW) @ Surface")
    print("  4. Wind + 3-hour Precipitation Accumulation (3HPA) @ Surface")
    print("  5. Wind + Total Cloud Water (TCW) @ Surface")
    print("-- Custom Settings --")
    print("  6. Choose Specific Settings")
    print()
    setting_choice = get_menu_choice_instant("Enter your choice (1-6): ", ['1', '2', '3', '4', '5', '6'])

    # Default variables
    overlay_param = ""
    height_param = "surface/level"
    step_hours = 2
    wind_choice = '1'     # Default to Wind ON
    anim_str = ""         # Default to Wind ON
    base_duration = 100   # Default to Normal Speed

    if setting_choice == '1':
        overlay_param = "wind"
    elif setting_choice == '2':
        overlay_param = "temp"
    elif setting_choice == '3':
        overlay_param = "total_precipitable_water"
    elif setting_choice == '4':
        overlay_param = "precip_3hr"
    elif setting_choice == '5':
        overlay_param = "total_cloud_water"
    elif setting_choice == '6':
        print("\n" + "=" * 60 + "\n")
        
        # --- CUSTOM OVERLAY (REQUIRES ENTER!) ---
        print("=== SELECT OVERLAY ===")
        print("  1. Wind Speed (Colored Map)")
        print("  2. Temperature (Temp)")
        print("  3. Relative Humidity (RH)")
        print("  4. Dew Point (Dew)")
        print("  5. Wet-Bulb Temperature (WBT)")
        print("  6. 3-hour Precipitation Accumulation (3HPA)")
        print("  7. Convective Available Potential Energy (CAPE)")
        print("  8. Total Precipitable Water (TPW)")
        print("  9. Total Cloud Water (TCW)")
        print(" 10. Mean Sea Level Pressure (MSLP)")
        print(" 11. Misery Index (MI)")
        print(" 12. Ultraviolet Index (UVI)")
        print(" 13. Wind Power Density (WPD)")
        print(" 14. Wind Lines Only (Clean Black Map)")
        print()
        
        ov_choice = get_menu_choice_enter("Enter overlay choice (1-14) and press ENTER: ", 14)
        
        overlays = [
            "wind", "temp", "rh", "dew_point", "wbt", "precip_3hr", "cape", 
            "total_precipitable_water", "total_cloud_water", 
            "mean_sea_level_pressure", "misery_index", "uv_index", 
            "wind_power_density", "off"
        ]
        overlay_param = overlays[ov_choice - 1]

        print("\n" + "=" * 60 + "\n")

        # --- CUSTOM HEIGHT ---
        print("=== SELECT HEIGHT ===")
        print("  1. Surface")
        print("  2. 1000hPa")
        print("  3. 850hPa")
        print("  4. 700hPa")
        print("  5. 500hPa")
        print("  6. 250hPa")
        print("  7. 70hPa")
        print("  8. 10hPa")
        print()
        
        ht_choice = get_menu_choice_instant("Enter height choice (1-8): ", ['1', '2', '3', '4', '5', '6', '7', '8'])
        
        height_map = {
            '1': "surface/level", '2': "isobaric/1000hPa", '3': "isobaric/850hPa", 
            '4': "isobaric/700hPa", '5': "isobaric/500hPa", '6': "isobaric/250hPa", 
            '7': "isobaric/70hPa", '8': "isobaric/10hPa"
        }
        height_param = height_map[ht_choice]

        print("\n" + "=" * 60 + "\n")

        # --- CUSTOM FRAME RATE ---
        print("=== SELECT FRAME RATE ===")
        print("  1. 1 Hour")
        print("  2. 2 Hours")
        print("  3. 3 Hours")
        print("  4. 6 Hours")
        print("  5. 12 Hours")
        print("  6. 24 Hours")
        print()
        
        fr_choice = get_menu_choice_instant("Enter frame rate choice (1-6): ", ['1', '2', '3', '4', '5', '6'])
        
        rate_map = {'1': 1, '2': 2, '3': 3, '4': 6, '5': 12, '6': 24}
        step_hours = rate_map[fr_choice]

        print("\n" + "=" * 60 + "\n")

        # --- CUSTOM WIND LINES TOGGLE ---
        print("=== TOGGLE WIND LINES ===")
        print("  1. ON  - Show animated wind particles (Default)")
        print("  2. OFF - Clean map (colors only, no moving lines)")
        print()
        wind_choice = get_menu_choice_instant("Enter choice (1-2): ", ['1', '2'])
        anim_str = "" if wind_choice == '1' else "anim=off/"

        print("\n" + "=" * 60 + "\n")

        # --- CUSTOM GIF PLAYBACK SPEED ---
        print("=== SELECT GIF PLAYBACK SPEED ===")
        print("  1. Normal (100ms - Default smooth animation)")
        print("  2. Slow   (150ms - Better for analyzing data)")
        print("  3. Slower (200ms - Step-by-step pace)")
        print()
        playback_choice = get_menu_choice_instant("Enter playback speed (1-3): ", ['1', '2', '3'])
        if playback_choice == '1':
            base_duration = 100
        elif playback_choice == '2':
            base_duration = 150
        elif playback_choice == '3':
            base_duration = 200

    print("\n" + "=" * 60)
    
    # ==========================================
    # HARDCODED SPEED & SIZE
    # ==========================================
    load_wait = 1000
    anim_wait = 1000
    speed_label = "Super Fast"

    # ==========================================
    # SMART AUTO-CORRECTOR
    # ==========================================
    surface_only_layers = [
        "total_precipitable_water", "total_cloud_water", "mean_sea_level_pressure", 
        "precip_3hr", "cape", "misery_index", "dew_point", "wbt", "uv_index"
    ]
    
    if overlay_param in surface_only_layers and "surface" not in height_param:
        print(f"\n  [!] SMART FIX: {overlay_param.upper()} is ONLY available at the Surface.")
        print("      Automatically switching height to 'Surface' so the map renders correctly!")
        height_param = "surface/level"
        
    elif overlay_param == "wind_power_density" and "surface" in height_param:
        print("\n  [!] SMART FIX: Wind Power Density (WPD) is NOT available at the Surface.")
        print("      Automatically switching height to '1000hPa' so the map renders correctly!")
        height_param = "isobaric/1000hPa"

    # ==========================================
    # SETTINGS TRANSLATOR FOR THE SCREEN OVERLAY
    # ==========================================
    overlay_labels = {
        "wind": "Wind", 
        "temp": "Temperature", 
        "rh": "Relative Humidity", 
        "dew_point": "Dew Point", 
        "wbt": "Wet-Bulb Temperature", 
        "precip_3hr": "3-Hour Precipitation Accumulation", 
        "cape": "CAPE", 
        "total_precipitable_water": "Total Precipitable Water", 
        "total_cloud_water": "Total Cloud Water", 
        "mean_sea_level_pressure": "Mean Sea Level Pressure", 
        "misery_index": "Misery Index", 
        "uv_index": "UV Index", 
        "wind_power_density": "Wind Power Density",
        "off": "Wind"
    }
    
    height_labels = {
        "surface/level": "Surface", 
        "isobaric/1000hPa": "1000hPa", 
        "isobaric/850hPa": "850hPa", 
        "isobaric/700hPa": "700hPa", 
        "isobaric/500hPa": "500hPa", 
        "isobaric/250hPa": "250hPa", 
        "isobaric/70hPa": "70hPa", 
        "isobaric/10hPa": "10hPa"
    }
    
    overlay_name = overlay_labels.get(overlay_param, overlay_param)
    height_name = height_labels.get(height_param, height_param)
    clean_map_tag = " (No Wind Lines)" if wind_choice == '2' else ""
    
    if wind_choice == '2':
        display_settings = f"{overlay_name} @ {height_name}{clean_map_tag}"
    else:
        if overlay_param in ["temp", "rh", "dew_point", "wbt", "misery_index"]:
            display_settings = f"Wind + {overlay_name} @ {height_name}"
        elif overlay_param in ["wind", "off"]:
            display_settings = f"Wind @ {height_name}"
        else:
            display_settings = f"Wind @ {height_name} + {overlay_name}"

    # ==========================================
    # CALCULATING FRAMES & TIMING
    # ==========================================
    frames = total_duration // step_hours
    
    print("\n  INITIALIZING BROWSER...")
    print(f"  Timeframe:  {tf_name.replace('_', ' ')}")
    print(f"  Overlay:    {overlay_param}")
    print(f"  Height:     {height_param}")
    print(f"  Wind Lines: {'OFF (Clean Map)' if wind_choice == '2' else 'ON'}")
    print(f"  Frame Rate: Every {step_hours} hour(s)")
    print(f"  Speed Mode: {speed_label} Mode")
    print(f"  Output Size: Medium (780x480)")
    print(f"  Total:      {frames} frames")
        
    if frames > 150:
        print("\n  [WARNING]: You are generating a large amount of frames.")
        print("             This will take a while to finish downloading.")
    if frames > 1000:
        print("\n  [CRITICAL]: Generating thousands of frames will take hours")
        print("              and consume massive amounts of computer RAM.")
        print("              Please let the script run uninterrupted!")
        
    print("=" * 60)
    print("WARNING: Please move your mouse away from the browser window!\n")

    if custom_start_date:
        start_date = custom_start_date
    else:
        now = datetime.utcnow()
        rounded_hour = (now.hour // 2) * 2
        base_date = now.replace(hour=rounded_hour, minute=0, second=0, microsecond=0)
        start_date = base_date + timedelta(hours=start_offset)
    
    images = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page(viewport={"width": 1280, "height": 720})

        for i in range(frames):
            current_time = start_date + timedelta(hours=i * step_hours)
            time_str = current_time.strftime("%Y/%m/%d/%H00Z")

            url = f"https://earth.nullschool.net/#{time_str}/wind/{height_param}/{anim_str}overlay={overlay_param}/orthographic=-45.05,89.62,1003"

            print(f"[{i+1}/{frames}] Loading data for {time_str} UTC...")
            page.goto(url)

            page.wait_for_timeout(load_wait)

            page.add_style_tag(content="""
                button, 
                [role='button'], 
                a[href*='app'], 
                #details, 
                #earth,
                #sponsor-link,
                .key,
                canvas[id='logo']
                { display: none !important; opacity: 0 !important; visibility: hidden !important; }
            """)

            anim_text = "particle animation" if wind_choice == '1' else "map colors"
            print(f"        -> Waiting for {anim_text} ({anim_wait // 1000} sec)...")
            page.wait_for_timeout(anim_wait)

            # --- ORIGINAL OVERLAY INJECTOR RESTORED WITH SIGNATURE ---
            display_date = current_time.strftime("%d-%m-%Y  %H:00 UTC")
            
            page.evaluate(f"""
                () => {{
                    let divSet = document.createElement('div');
                    divSet.innerHTML = '{display_settings}';
                    divSet.style.position = 'absolute';
                    divSet.style.bottom = '100px';
                    divSet.style.left = '110px';
                    divSet.style.color = 'white';
                    divSet.style.fontSize = '26px';
                    divSet.style.fontFamily = 'Arial, sans-serif';
                    divSet.style.fontWeight = 'bold';
                    divSet.style.textShadow = '2px 2px 4px black, -1px -1px 0 black, 1px -1px 0 black, -1px 1px 0 black, 1px 1px 0 black';
                    divSet.style.zIndex = '9999';
                    document.body.appendChild(divSet);

                    let divTime = document.createElement('div');
                    divTime.innerHTML = '{display_date}';
                    divTime.style.position = 'absolute';
                    divTime.style.bottom = '105px';
                    divTime.style.right = '190px';
                    divTime.style.color = 'white';
                    divTime.style.fontSize = '26px';
                    divTime.style.fontFamily = 'Arial, sans-serif';
                    divTime.style.fontWeight = 'bold';
                    divTime.style.textShadow = '2px 2px 4px black, -1px -1px 0 black, 1px -1px 0 black, -1px 1px 0 black, 1px 1px 0 black';
                    divTime.style.zIndex = '9999';
                    document.body.appendChild(divTime);
                    
                    let divMark = document.createElement('div');
                    divMark.innerHTML = 'Nullschool | Automated by FreeGrass';
                    divMark.style.position = 'absolute';
                    divMark.style.bottom = '80px';
                    divMark.style.right = '190px';
                    divMark.style.color = 'white';
                    divMark.style.fontSize = '16px';
                    divMark.style.fontFamily = 'Arial, sans-serif';
                    divMark.style.fontWeight = 'bold';
                    divMark.style.textShadow = '2px 2px 4px black, -1px -1px 0 black, 1px -1px 0 black, -1px 1px 0 black, 1px 1px 0 black';
                    divMark.style.zIndex = '9999';
                    document.body.appendChild(divMark);
                }}
            """)

            filename = f"nullschool_temp_frame_{i:03d}.png"
            page.screenshot(path=filename)
            
            # --- CROP LEFT, RIGHT, AND BOTTOM ---
            with Image.open(filename) as img:
                cropped = img.crop((80, 0, 1120, 640))
                cropped.save(filename)

            images.append(filename)

        browser.close()

    # === ASSEMBLE THE GIF ===
    print("\nAll screenshots captured! Assembling the Medium GIF...")
    
    end_date = start_date + timedelta(hours=total_duration)
    date_str = f"{start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}"
    
    safe_settings = display_settings.replace(" @ ", " at ").replace("/", "_").replace("\\", "_").replace(":", "")
    base_filename = f"{date_str} - {safe_settings}"
    
    frames_imgs = [Image.open(img) for img in images]
    
    if not frames_imgs:
        print("Error: No valid images were generated.")
        return

    # Use the dynamic base_duration selected by the user
    last_frame_pause = 1200   
    durations = [base_duration] * (len(frames_imgs) - 1) + [last_frame_pause]

    out_name = f"{base_filename}.gif"
    
    # Resize and save strictly as Medium (780x480)
    medium_frames = [img.resize((780, 480), Image.Resampling.LANCZOS) for img in frames_imgs]
    medium_frames[0].save(
        out_name,
        save_all=True,
        append_images=medium_frames[1:],
        duration=durations, 
        loop=0,
        optimize=True,
    )

    # Cleanup temporary PNGs
    for img in images:
        os.remove(img)

    print("=" * 60)
    print("  ✅ SUCCESS! YOUR GIF IS READY!")
    print("=" * 60)
    print(f"  Saved: {os.path.abspath(out_name)}")
    print(f"  Frame count: {len(frames_imgs)}")
    print("=" * 60)

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f"\nAn error occurred: {e}")