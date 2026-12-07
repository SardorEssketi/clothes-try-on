"""Start the kiosk backend.

    python -m cli.serve            # MockEngine (default): free, no API calls
    python -m cli.serve --real     # OpenAI: shows the caps and cost per photo, asks you to type YES
    python -m cli.serve --lan      # listen on all interfaces so phones on the Wi-Fi can open QR links
"""
from __future__ import annotations

import argparse
import os
import sys

import uvicorn

from app.budget import BudgetGuard, estimate
from app.config import path, profile, settings


def confirm_real() -> bool:
    s = settings()
    prof = profile()
    b = s["budget"]
    guard = BudgetGuard(path(s["catalog"]["db_path"]), int(b["max_real_per_run"]), int(b["max_real_per_day"]))
    worst = estimate([[None] * int(prof["max_items"])], prof, s["pricing"], s["estimate"])
    best = estimate([[None]], prof, s["pricing"], s["estimate"])
    print(f"KIOSK REAL MODE - model {prof['model']}, quality {prof['quality']}, size {prof['size']}")
    print(f"  Each photo is one paid call: ~${best.per_call[0]:.3f} (1 item) to ~${worst.per_call[0]:.3f} "
          f"({prof['max_items']} items), estimate.")
    print(f"  Caps: {b['max_real_per_run']} per server run, {b['max_real_per_day']} per day; "
          f"used today {guard.today_count()}. Repeated identical requests come from the cache for free.")
    try:
        return input("Type YES to allow real calls from the kiosk: ").strip() == "YES"
    except EOFError:
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--real", action="store_true", help="use OpenAI (costs money; asks to confirm)")
    ap.add_argument("--lan", action="store_true", help="listen on 0.0.0.0 for phones on the Wi-Fi")
    args = ap.parse_args()
    os.environ["KIOSK_REAL"] = "0"
    if args.real:
        if not confirm_real():
            print("Cancelled. Start without --real to use the MockEngine.")
            sys.exit(1)
        os.environ["KIOSK_REAL"] = "1"
    port = int(settings()["storage"]["port"])
    uvicorn.run("app.main:app", host="0.0.0.0" if args.lan else "127.0.0.1", port=port)


if __name__ == "__main__":
    main()
