from __future__ import annotations
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from streamlit.web import cli as stcli

def open_browser():
    time.sleep(5)
    webbrowser.open("http://127.0.0.1:8501")

if __name__ == "__main__":
    os.environ.setdefault("STREAMLIT_SERVER_HEADLESS", "true")
    os.environ.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "false")

    # PyInstaller extracts bundled files into _MEIPASS when using --onefile.
    if getattr(sys, "frozen", False):
        app_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    else:
        app_dir = Path(__file__).resolve().parent

    app_file = app_dir / "app.py"
    if not app_file.is_file():
        raise FileNotFoundError(f"Fichier app.py introuvable dans le paquet : {app_dir}")

    os.chdir(app_dir)
    threading.Thread(target=open_browser, daemon=True).start()
    sys.argv = [
        "streamlit", "run", str(app_file),
        "--server.headless=true",
        "--server.address=127.0.0.1",
        "--server.port=8501",
        "--browser.gatherUsageStats=false"
    ]
    stcli.main()
