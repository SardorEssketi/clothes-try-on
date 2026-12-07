"""Milestone 1 engine smoke test: 2 people x 2 outfits, then an HTML report.

    python -m cli.smoke_test              # MockEngine, free (default)
    python -m cli.smoke_test --real       # OpenAI, test profile; shows cost estimate and asks to confirm

Calls run one at a time. Real calls go through the budget guard (caps, cache, usage CSV).
"""
from __future__ import annotations

import argparse
import html
import shutil
import sys
from datetime import datetime
from pathlib import Path

import yaml

from app.budget import BudgetExceeded, build_service, estimate
from app.catalog import get_catalog
from app.config import ROOT, settings
from app.engines.base import OutfitItem
from app.engines.openai_engine import EngineError, RateLimitStop
from app.outfit import get_rules


def load_plan(rules, catalog):
    with open(ROOT / "samples" / "smoke_outfits.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    plan, problems = [], []
    for person in cfg["people"]:
        photo = ROOT / person["photo"]
        if not photo.exists():
            problems.append(f"missing person photo: {person['photo']}")
        for kind, ids in person["outfits"].items():
            products = []
            for pid in ids:
                p = catalog.get_product(pid)
                if p is None:
                    problems.append(f"unknown product {pid}")
                    continue
                if catalog.image_file(p) is None:
                    problems.append(f"missing product image for {pid}: {p.image_path}")
                products.append(p)
            plan.append((person["id"], photo, kind, products))
    return plan, problems


def to_items(products, rules, catalog) -> list[OutfitItem]:
    return [
        OutfitItem(product_id=p.id, name=p.name["en"], slot=p.category, subtype=p.subtype,
                   worn=rules.worn(p), image=catalog.image_file(p))
        for p in rules.layered(products)
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", action="store_true", help="use the OpenAI engine (paid)")
    ap.add_argument("--profile", default=None, help="profile name (default: settings.profile)")
    args = ap.parse_args()

    s = settings()
    profile_name = args.profile or s["profile"]
    if profile_name == "final" and args.real:
        print("Note: the 'final' profile is in use.")
    rules, catalog = get_rules(), get_catalog()
    plan, problems = load_plan(rules, catalog)
    if problems:
        print("Cannot run:\n  " + "\n  ".join(problems))
        return 2

    service = build_service(real=args.real, profile_name=profile_name)
    prof = service.profile
    runs = []
    for person_id, photo, kind, products in plan:
        errs = rules.validate(products, int(prof["max_items"]))
        if errs:
            print(f"{person_id}/{kind}: invalid outfit: {errs}")
            return 2
        runs.append((person_id, photo, kind, products, to_items(products, rules, catalog)))

    if args.real:
        est = estimate([r[4] for r in runs], prof, s["pricing"], s["estimate"])
        print(f"REAL RUN - model {prof['model']}, quality {prof['quality']}, size {prof['size']}")
        for (pid, _, kind, _, items), c in zip(runs, est.per_call):
            print(f"  {pid}/{kind}: {1 + len(items)} input images  ~${c:.4f}")
        print(f"  Total: {est.calls} calls, {est.input_images} input images, estimated ${est.total:.4f}")
        print("  (cached results are free; estimate assumes "
              f"{s['estimate']['input_image_tokens_per_image']} tokens per input image - not stated in docs)")
        print(f"  Caps: {service.guard.remaining()} real calls left "
              f"(per run {service.guard.max_per_run}, per day {service.guard.max_per_day}, "
              f"used today {service.guard.today_count()})")
        try:
            answer = input("Type YES to make these calls: ")
        except EOFError:
            answer = ""
        if answer.strip() != "YES":
            print("Cancelled. No calls made.")
            return 1

    out_dir = ROOT / "reports" / f"smoke_{datetime.now():%Y%m%d_%H%M%S}_{'real' if args.real else 'mock'}"
    (out_dir / "img").mkdir(parents=True)
    rows = []
    for person_id, photo, kind, products, items in runs:
        label = f"{person_id}/{kind}"
        print(f"{label}: generating ...", flush=True)
        try:
            outcome = service.generate(photo, items, label=label)
        except BudgetExceeded as e:
            print(f"STOP: {e}")
            rows.append((person_id, photo, kind, products, None, f"stopped: {e}"))
            break
        except RateLimitStop as e:
            print(f"STOP (rate limit): {e}")
            rows.append((person_id, photo, kind, products, None, f"rate limited: {e}"))
            break
        except EngineError as e:
            print(f"{label}: FAILED - {e}")
            rows.append((person_id, photo, kind, products, None, f"failed: {e}"))
            continue
        r = outcome.result
        ext = ".png" if r.mime == "image/png" else ".jpg"
        res_name = f"{person_id}_{kind}{ext}"
        (out_dir / "img" / res_name).write_bytes(r.image)
        note = "cache hit (free)" if outcome.cache_hit else f"{r.latency_s:.1f} s, ${r.cost_usd:.4f}"
        print(f"{label}: done - {note}")
        rows.append((person_id, photo, kind, products, (res_name, outcome), ""))

    write_report(out_dir, rows, catalog, prof, args.real)
    print(f"\nReport: {out_dir / 'index.html'}")
    if args.real:
        print(f"Usage log: {ROOT / s['budget']['usage_csv']}")
    return 0


def write_report(out_dir: Path, rows, catalog, prof, real: bool) -> None:
    copied = set()

    def copy(src: Path, name: str) -> str:
        if name not in copied:
            shutil.copy(src, out_dir / "img" / name)
            copied.add(name)
        return f"img/{name}"

    total_cost, total_time, n = 0.0, 0.0, 0
    blocks = []
    for person_id, photo, kind, products, res, err in rows:
        person_src = copy(photo, f"person_{person_id}{photo.suffix}")
        items_html = "".join(
            f'<figure><img src="{copy(catalog.image_file(p), p.id + catalog.image_file(p).suffix)}">'
            f"<figcaption>{html.escape(p.category)}<br>{html.escape(p.name['en'])}</figcaption></figure>"
            for p in products
        )
        if res:
            name, outcome = res
            r = outcome.result
            if not outcome.cache_hit:
                total_cost += r.cost_usd
                total_time += r.latency_s
                n += 1
            t = r.tokens
            meta = ("cache hit - no cost" if outcome.cache_hit else
                    f"<b>{r.latency_s:.1f} s</b> &middot; <b>${r.cost_usd:.4f}</b><br>"
                    f"tokens in {t.get('input_tokens', '-')} (image {t.get('input_image_tokens', '-')}, "
                    f"text {t.get('input_text_tokens', '-')}) &middot; out {t.get('output_tokens', '-')}")
            result_html = f'<img class="res" src="img/{name}"><p class="meta">{meta}</p>'
        else:
            result_html = f'<p class="err">{html.escape(err)}</p>'
        blocks.append(
            f'<section><h2>{html.escape(person_id)} &middot; {html.escape(kind)}</h2><div class="row">'
            f'<div class="col"><h3>Person</h3><img class="person" src="{person_src}"></div>'
            f'<div class="col items"><h3>Items (layer order)</h3>{items_html}</div>'
            f'<div class="col"><h3>Result</h3>{result_html}</div></div></section>'
        )
    summary = (f"{n} paid calls &middot; total ${total_cost:.4f} &middot; avg {total_time / n:.1f} s"
               if n else "no paid calls")
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>Smoke test</title>
<style>
body{{font-family:system-ui,sans-serif;margin:24px;background:#faf8f4;color:#222}}
section{{background:#fff;border-radius:16px;padding:16px 20px;margin:0 0 20px;box-shadow:0 1px 3px #0001}}
.row{{display:flex;gap:24px;align-items:flex-start}} .col h3{{margin:0 0 8px;font-size:14px;color:#777}}
img.person,img.res{{max-height:520px;border-radius:10px}} .items{{display:flex;flex-wrap:wrap;gap:8px;max-width:360px}}
.items h3{{width:100%}} figure{{margin:0;width:110px;font-size:12px}} figure img{{width:110px;height:110px;object-fit:contain;background:#f2f0ec;border-radius:8px}}
.meta{{font-size:14px}} .err{{color:#b00;font-weight:600}}
</style></head><body>
<h1>Engine smoke test &middot; {'REAL' if real else 'MOCK'} &middot; {html.escape(prof['model'])} / {html.escape(prof['quality'])} / {html.escape(prof['size'])}</h1>
<p>{summary}</p>
{''.join(blocks)}
</body></html>"""
    (out_dir / "index.html").write_text(doc, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
