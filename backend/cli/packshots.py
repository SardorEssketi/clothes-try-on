"""Generate sample packshots for catalog products marked `image_source: generated` that have no
image yet in samples/products/. Costs money: shows the plan and estimate, asks you to type YES.

    python -m cli.packshots --dry-run     # plan and estimate only, no calls
    python -m cli.packshots               # plan, estimate, confirm, generate (within the caps)

Each image counts toward the same caps as try-on calls (per run and per day) and is cached:
running again never pays twice for the same prompt. After each image the product prep runs.
"""
from __future__ import annotations

import argparse
import sys

import yaml

from app.budget import BudgetExceeded, BudgetGuard, ResultCache, UsageLog
from app.catalog import get_catalog
from app.config import ROOT, path, settings
from app.engines.openai_engine import EngineError, ImagesClient, RateLimitStop
from app.engines.packshot import PackshotGenerator, estimate_per_image, packshot_cache_key, packshot_prompt
from cli.prep_products import prep


def planned() -> list[dict]:
    """Rows of samples/catalog.yaml with image_source: generated and no original image yet."""
    rows = yaml.safe_load((ROOT / "samples" / "catalog.yaml").read_text(encoding="utf-8"))["products"]
    catalog = get_catalog()
    out = []
    for r in rows:
        if r.get("image_source") != "generated":
            continue
        p = catalog.get_product(r["id"])
        if p is None:
            raise SystemExit(f"{r['id']} is not in the database: run  python -m cli.seed_catalog  first")
        if catalog.original_file(p) is None:
            if not r.get("look"):
                raise SystemExit(f"{r['id']}: image_source is 'generated' but there is no 'look' description")
            out.append(r)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="show the plan and estimate, make no calls")
    args = ap.parse_args()

    s = settings()
    prof = s["packshot"]
    b = s["budget"]
    todo = planned()
    if not todo:
        print("Nothing to generate: every 'generated' product already has an image.")
        return 0

    guard = BudgetGuard(path(s["catalog"]["db_path"]), int(b["max_real_per_run"]), int(b["max_real_per_day"]))
    cache = ResultCache(path(b["cache_dir"]))
    per = estimate_per_image(prof, s["pricing"])
    cached = sum(1 for r in todo if cache.get(packshot_cache_key(packshot_prompt(r["look"], r["category"]), prof)))
    paid = len(todo) - cached
    this_run = min(paid, guard.remaining())

    print(f"PACKSHOTS - model {prof['model']}, quality {prof['quality']}, size {prof['size']}, no input images")
    for r in todo:
        print(f"  {r['id']:<34} {r['name']['en']}")
    print(f"  Images: {len(todo)} ({cached} already cached, free). Paid calls: {paid} x ~${per:.4f} = ~${paid * per:.3f}")
    print(f"  Caps: {b['max_real_per_run']} per run, {b['max_real_per_day']} per day; used today {guard.today_count()}."
          f" This run can make {this_run} paid call(s), ~${this_run * per:.3f}.")
    if args.dry_run:
        print("Dry run: no calls made.")
        return 0
    try:
        if input("Type YES to make these calls: ").strip() != "YES":
            print("Cancelled. No calls made.")
            return 1
    except EOFError:
        print("Cancelled. No calls made.")
        return 1

    gen = PackshotGenerator(prof, ImagesClient(
        s["pricing"][prof["model"]], float(s["openai"]["http_timeout_s"]), float(b["rate_limit_retry_wait_s"])))
    log = UsageLog(path(b["usage_csv"]))
    out_dir = path(s["catalog"]["products_dir"])
    made, spent = [], 0.0
    for r in todo:
        prompt = packshot_prompt(r["look"], r["category"])
        key = packshot_cache_key(prompt, prof)
        res = cache.get(key)
        hit = res is not None
        if not hit:
            try:
                guard.check()
            except BudgetExceeded as e:
                print(f"Stopped: {e}.")
                break
            guard.record()
            try:
                res = gen.generate(prompt)
            except (RateLimitStop, EngineError) as e:
                log.write(label=f"packshot/{r['id']}", profile=prof, input_images=0, cache_hit=False,
                          res=None, status=f"error: {type(e).__name__}")
                print(f"{r['id']}: FAILED - {e}. Stopping.")
                break
            cache.put(key, res)
            spent += res.cost_usd
        log.write(label=f"packshot/{r['id']}", profile=prof, input_images=0, cache_hit=hit, res=res,
                  status="cache" if hit else "ok")
        (out_dir / f"{r['id']}.jpg").write_bytes(res.image)
        made.append(r["id"])
        print(f"{r['id']}: {'cached' if hit else f'{res.latency_s:.1f} s, ${res.cost_usd:.4f}'}")

    if made:
        done, not_white, _ = prep(made)
        print(f"Prepped {done} image(s).{' Not on white: ' + ', '.join(not_white) if not_white else ''}")
    left = len(planned())
    print(f"Done: {len(made)} image(s), ${spent:.4f} spent. Still without an image: {left}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
