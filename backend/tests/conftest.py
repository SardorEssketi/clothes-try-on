import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))


def pytest_sessionstart(session):
    # Make sure the sample catalog is loaded before API tests run.
    subprocess.run([sys.executable, "-m", "cli.seed_catalog"], cwd=BACKEND, check=True,
                   capture_output=True)
