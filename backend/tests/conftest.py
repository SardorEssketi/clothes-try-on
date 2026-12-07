import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# The tests use the sample catalog (catalog.yaml), whatever the PC is set to (settings.yaml).
os.environ["KIOSK_CATALOG"] = "sample"


def pytest_sessionstart(session):
    # Make sure the sample catalog is loaded before API tests run.
    subprocess.run([sys.executable, "-m", "cli.seed_catalog"], cwd=BACKEND, check=True,
                   capture_output=True)
