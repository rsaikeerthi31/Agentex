"""Starts the backend and the website together: python run.py"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
PYTHON = [sys.executable, "-m"]

processes = [
    subprocess.Popen([*PYTHON, "uvicorn", "app.api:app", "--port", "8000"], cwd=ROOT),
    subprocess.Popen([*PYTHON, "streamlit", "run", "ui/website.py",
                      "--server.address", "127.0.0.1", "--server.port", "8501"], cwd=ROOT),
]
print("\nWebsite: http://localhost:8501    API: http://localhost:8000/docs    Press Ctrl+C to stop.\n")
try:
    while all(p.poll() is None for p in processes):  # if one stops, stop the other too
        time.sleep(1)
except KeyboardInterrupt:
    pass
finally:
    for p in processes:
        p.terminate()
