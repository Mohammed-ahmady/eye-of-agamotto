"""
Gaze Mouse System - Launcher
==============================
Starts the backend server and opens the tracker UI in a dedicated
Chromium App Mode window. This approach:
  1. Uses Chrome's full JS engine (WebGazer fully compatible)
  2. Avoids background-tab throttling (app-mode windows are treated as desktop apps)
  3. After calibration, auto-resizes to a tiny always-on-top corner widget
"""

import subprocess
import sys
import os
import signal
import time

# --- Configuration ---
VIRTUAL_DISPLAY = ':99'
SERVER_HOST = 'localhost'
SERVER_PORT = 5000
HTTP_PORT   = 8000         # Static file server port
APP_URL     = f'http://{SERVER_HOST}:{HTTP_PORT}/index.html'

# Save the real display BEFORE anything modifies it (usually ':0' or ':1')
REAL_DISPLAY = os.environ.get('DISPLAY', ':0')

# After calibration the window shrinks to this size and sticks to the corner
MINI_WIDTH  = 1
MINI_HEIGHT = 1

# ------------------------------------------------------------------ #

from screeninfo import get_monitors

def get_real_screen_resolution():
    try:
        m = get_monitors()[0]
        return m.width, m.height
    except Exception:
        return 1920, 1080

def start_xvfb(width, height):
    """Start a virtual framebuffer at the real screen resolution."""
    res = f'{width}x{height}x24'
    print(f"Starting virtual display {VIRTUAL_DISPLAY} at {res} ...")
    proc = subprocess.Popen(
        ['Xvfb', VIRTUAL_DISPLAY, '-screen', '0', res, '-nolisten', 'tcp'],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        preexec_fn=os.setsid,
    )
    time.sleep(1.5)
    return proc

def find_chromium():
    """Return the path to a suitable Chromium/Chrome binary."""
    candidates = [
        'chromium-browser',
        'chromium',
        'google-chrome',
        'google-chrome-stable',
    ]
    for name in candidates:
        try:
            path = subprocess.check_output(['which', name], stderr=subprocess.DEVNULL).decode().strip()
            if path:
                print(f"Found browser: {path}")
                return path
        except subprocess.CalledProcessError:
            continue
    return None


def start_backend():
    """Start server.py using the virtual environment Python."""
    python = './.venv/bin/python' if os.path.exists('./.venv/bin/python') else sys.executable
    print(f"Starting backend server with: {python} server.py")
    proc = subprocess.Popen(
        [python, 'server.py'],
        stdout=sys.stdout,
        stderr=sys.stderr,
        preexec_fn=os.setsid,
    )
    time.sleep(2)  # Give the server time to bind
    return proc


def start_http_server():
    """Start a simple static file server for index.html / app.js."""
    proc = subprocess.Popen(
        [sys.executable, '-m', 'http.server', str(HTTP_PORT)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        preexec_fn=os.setsid,
    )
    return proc


def open_chromium_app(browser_path, width, height):
    """
    Open the tracker in Chromium App Mode hidden on the virtual display.
    """
    env = os.environ.copy()
    env['DISPLAY'] = VIRTUAL_DISPLAY
    
    user_data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'chrome_profile')
    args = [
        browser_path,
        f'--app={APP_URL}',
        f'--user-data-dir={user_data_dir}',
        f'--window-size={width},{height}',
        '--window-position=0,0',
        '--no-first-run',
        '--disable-infobars',
        '--disable-session-crashed-bubble',
        '--disable-background-timer-throttling',
        '--disable-renderer-backgrounding',
        '--disable-backgrounding-occluded-windows',
        '--disable-features=CalculateNativeWinOcclusion',
        '--use-fake-ui-for-media-stream',
        '--autoplay-policy=no-user-gesture-required',
        '--ignore-gpu-blocklist',
        '--enable-webgl',
    ]
    print(f"Launching Chromium App on virtual display {VIRTUAL_DISPLAY}...")
    return subprocess.Popen(args, env=env, preexec_fn=os.setsid)

def start_hud():
    env = os.environ.copy()
    env['DISPLAY'] = REAL_DISPLAY
    print(f"Launching HUD overlay on {REAL_DISPLAY} ...")
    return subprocess.Popen(
        [sys.executable, 'hud.py'],
        env=env,
        stdout=sys.stdout,
        stderr=sys.stderr,
        preexec_fn=os.setsid
    )

def start_calibration():
    env = os.environ.copy()
    env['DISPLAY'] = REAL_DISPLAY
    print(f"Launching calibration overlay on {REAL_DISPLAY} ...")
    return subprocess.Popen(
        [sys.executable, 'calibration.py'],
        env=env,
        stdout=sys.stdout,
        stderr=sys.stderr,
        preexec_fn=os.setsid
    )

# ------------------------------------------------------------------ #

if __name__ == '__main__':
    browser = find_chromium()
    if not browser:
        print("ERROR: No Chromium/Chrome browser found on this system.")
        print("Install with: sudo apt install chromium-browser")
        sys.exit(1)

    sw, sh = get_real_screen_resolution()
    print(f"Screen resolution: {sw}x{sh}")

    procs = []

    try:
        # 0. Start Virtual Display
        xvfb = start_xvfb(sw, sh)
        procs.append(xvfb)

        # 1. Start backend services
        backend = start_backend()
        procs.append(backend)

        # Only start HTTP server if the user isn't already running one
        http_proc = start_http_server()
        procs.append(http_proc)

        # 2. Open Chromium on virtual display
        browser_proc = open_chromium_app(browser, sw, sh)
        procs.append(browser_proc)

        # 3. Start HUD on real display
        hud = start_hud()
        procs.append(hud)

        print("\nWaiting 5s for WebGazer to initialize...")
        time.sleep(5)

        # 4. Start Calibration Overlay on real display
        calib = start_calibration()
        procs.append(calib)

        print("\n" + "="*55)
        print("  Gaze Mouse System is running (Native OS Mode)!")
        print(f"  Browser  : hidden (virtual display {VIRTUAL_DISPLAY})")
        print(f"  Calibrate: Full-screen native UI on {REAL_DISPLAY}")
        print("  Press Ctrl+C here to stop everything.")
        print("="*55 + "\n")

        # Wait for calibration to finish
        calib.wait()
        print("\nCalibration complete — gaze control is now active.")
        
        browser_proc.wait()

    except KeyboardInterrupt:
        print("\nShutting down...")

    finally:
        for p in procs:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
            except Exception:
                pass
        print("All services stopped.")
