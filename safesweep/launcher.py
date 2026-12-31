"""Start the dashboard and show it in its own window."""

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def find_browser():
    """Edge and Chrome can show a page as a separate app window."""
    folders = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
    for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
        for folder in filter(None, folders):
            if (Path(folder) / tail).is_file():
                return str(Path(folder) / tail)
    return shutil.which("google-chrome") or shutil.which("chromium")


def wait_until_ready(server, url, seconds=90):
    end = time.time() + seconds
    while time.time() < end and server.poll() is None:
        try:
            urllib.request.urlopen(url + "/_stcore/health", timeout=2).close()
            return True
        except OSError:
            time.sleep(0.3)
    return False


def main():
    port = free_port()
    url = f"http://localhost:{port}"
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true", "--server.port", str(port)],
        cwd=HERE, stdout=subprocess.DEVNULL)
    try:
        if not wait_until_ready(server, url):
            print("SafeSweep could not start.")
            return 1
        print("SafeSweep is open. Close its window, or this one, to stop it.")
        browser = find_browser()
        if browser:
            profile = Path(tempfile.gettempdir()) / "safesweep-window"
            started = time.time()
            subprocess.run([browser, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1400,900",
                            "--no-first-run", "--no-default-browser-check"], stderr=subprocess.DEVNULL)
            if time.time() - started > 5:
                return 0
        else:
            webbrowser.open(url)
        server.wait()
        return 0
    except KeyboardInterrupt:
        return 0
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    sys.exit(main())
