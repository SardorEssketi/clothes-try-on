# Try-On Kiosk

An in-store touchscreen app. A visitor picks an outfit and stands in front of a camera. The app then generates an image of them wearing the outfit.

- **Backend:** Python 3.12 + FastAPI + SQLite (`backend/`)
- **Frontend:** React + Vite + Tailwind v4 + shadcn/ui (`frontend/`), portrait 1080×1920
- **Config:** `config/settings.yaml` (engine, profiles, caps, storage) and `config/slots.yaml` (outfit slots)
- **UI strings:** `frontend/src/i18n/strings.ts` (uz / ru / en)
- **Theme tokens:** `frontend/src/theme/theme.css` (the only place for colours, radius, spacing and type)

All development and tests use the **MockEngine** (no API calls, zero cost). Real OpenAI calls only run when you pass an explicit `--real` flag (smoke test CLI or `cli.serve`).

## Detected machine

Windows 11 Pro, PowerShell. Python 3.12.6 (launcher `py -3.12`), Node 24.14, npm 11.9, git 2.53.
All commands below are for **PowerShell**, run from the project root `D:\scripts\clothes_try-on_photo`.

## One-time install

```powershell
# 1. Secrets: create .env from the example and put your key in it (never commit .env)
Copy-Item .env.example .env      # skip if .env already exists
notepad .env                     # OPENAI_API_KEY=sk-...

# 2. Backend
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m cli.seed_catalog      # loads samples/catalog.yaml into data/kiosk.sqlite
cd ..

# 3. Frontend
cd frontend
npm install
cd ..
```

## Run (two terminals)

```powershell
# Terminal 1 - backend API on http://127.0.0.1:8000 (MockEngine: free, no API calls)
cd backend
.\.venv\Scripts\python -m cli.serve
#   add --lan  so phones on the Wi-Fi can open the QR link (see the firewall note below)
#   add --real to use OpenAI: prints the caps and cost per photo, asks you to type YES

# Terminal 2 - kiosk UI on http://localhost:5173
cd frontend
npm run dev
```

Open http://localhost:5173. The page scales a 1080×1920 portrait canvas to fit the window. On the kiosk screen, use the browser in fullscreen (F11) or kiosk mode.

> **LAN mode (QR links):** phones on the Wi-Fi must reach the backend. To allow that, start it with `python -m cli.serve --lan` and allow port 8000 through Windows Firewall:
> `New-NetFirewallRule -DisplayName "Try-On Kiosk 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private` (run once, as Administrator).

## Tests (MockEngine only)

```powershell
cd backend
.\.venv\Scripts\python -m pytest
```

```powershell
cd frontend
npm run build      # type-check + production build
```

## Engine smoke test (Milestone 1)

2 people × 2 outfits, defined in `samples/smoke_outfits.yaml`. Writes an HTML report to `reports/` (git-ignored).

```powershell
cd backend
.\.venv\Scripts\python -m cli.smoke_test            # MockEngine: free, no API calls
.\.venv\Scripts\python -m cli.smoke_test --real     # OpenAI, "test" profile: prints calls + estimated cost, asks you to type YES
```

Real calls run one at a time and stop at the caps (5 per run, 20 per day). On a rate-limit error the run waits and retries once, then stops and reports. Identical requests are served from `data/cache/` at no cost. Each call's tokens and cost are logged to `data/usage.csv`.

## Kiosk flow (Milestone 2, MockEngine)

Attract loop (tap to start) -> catalog (opens on Women; one-tap Women/Men switch at the top; products without an image yet are hidden) + outfit tray -> camera (body outline, 3-2-1) -> generating -> result with QR.
- Startup: the kiosk shows "Getting ready" for about 10 s while the pose model loads and runs once.
  On the GPU the model's first detection freezes the page for 5-9 s (shader compile, measured on an
  RTX 4050); doing it at startup means a visitor never sees the camera screen freeze.
- Start screen: only clothes roll (tops, outerwear, bottoms, one-pieces), mixed across categories.
- Catalog tabs: drag the row with a finger or mouse (with momentum; mouse wheel scrolls it too). A tab is
  selected only by a tap; starting a drag on a tab no longer switches tabs.
- Generating screen: an **estimated** progress bar (OpenAI reports no progress). It follows the usual
  generation time, the median of the last 20 real runs with the current model in `data/usage.csv`
  (20 s before the first run; the mock delay on the mock engine), and jumps to 100% when the image arrives.

Any screen except attract and generating asks "Are you still there?" after 50 s without a touch and returns to the start at 60 s (`kiosk.idle_reset_s`).

- In MockEngine mode the result is a grey copy of the photo labelled "MOCK RESULT", after a 4 s pause (`kiosk.mock_delay_s`) so the generating screen can be seen.
- No camera on this PC? The camera screen offers **Test photo: woman / man** (MockEngine only), using `samples/people/`.
- The captured photo is written to `data/captures/` only for the duration of the call, then deleted.
- UI components come from 21st.dev (search + fetch, adapted for touch): hero-3, originui dialog, balick segmented-control, kuratlielia tabs, deltacomponents product-card, HextaUI chip, unlumen animate-digits, starc007 image-generation, kevingirelli qr-code. Each file names its source at the top.

## Quality (Milestone 3)

- **Framing check** (browser, MediaPipe Pose Landmarker lite, Apache-2.0; model and WASM served from
  `frontend/public/mediapipe/`, no internet). The visitor can stand anywhere: the 2:3 photo area follows them,
  and the outline is only a guide. Passes when the body points the **outfit** needs are inside the photo
  with a small margin:
  - shoes selected: down to the feet; bottom or one-piece: down to the ankles; otherwise: head to hips;
  - the head always (eyes, nose, mouth and the estimated top of the head); exactly one person.
  - One hint at a time, in large text: the first rule that fails.
  - Tolerances in `config/settings.yaml` -> `framing`: `margin` 0.02, `min_visibility` 0.3, `hold_s` 0.8.
- **Hidden settings screen** (staff): press and hold the **top-left corner of the start screen for 3 s**.
  Camera device, rotation 0 / 90 / 270 (a webcam mounted sideways, long side vertical), mirror preview
  on/off, debug overlay on/off (landmarks: green = needed and OK, red = failing; the failing rule is
  printed on top), and a **field-of-view tool**: stand in view, set your height and distance, and it
  shows the vertical field of view and the distance needed for a full-body shot. Saved on this machine
  in `data/kiosk_local.json` (only the kiosk itself can save; defaults in `config/settings.yaml` -> `camera`).
  The camera is always asked for its highest resolution.
- **Hands-free photo**: framed for `framing.hold_s` (a bar fills under the hint), then the 3-2-1 starts
  by itself. Stepping out during the countdown stops it. The button still works; `hold_s: 0` turns this off.
- **Burst of 5 frames** 120 ms apart after the countdown; the best-framed, sharpest frame is kept. If no
  frame is well framed, the visitor is told what to fix and tries again.
- **Product image prep**: `python -m cli.prep_products` (trim the white border, centre on a white 1024 px
  square). Output in `data/products/`, used by the UI and engine; originals untouched. It lists images
  whose background is not plain white. Background removal is skipped for now; the hook is
  `BackgroundRemover` in `app/imaging/product_prep.py`, selected by `product_prep.background_removal`.
- **Face drift check** (OpenCV Zoo YuNet + SFace; get the models with `python -m cli.fetch_face_models`):
  after each generation the visitor's face is compared with the face in the result (cosine similarity).
  - `test` profile: **measure only**. The score goes to the `face_similarity` column of the usage CSV; never regenerates.
  - `final` profile: below `quality.face_drift.min_similarity` (0.40) it **regenerates once** (one extra
    paid call, counted in the caps, skipped when the cap is reached) and keeps the closer result.
  - No face found in either image: not judged, no regeneration. Only the score is kept; no face data.
  - Calibration (M1 smoke-test results, no API calls): same person 0.51-0.89, different people <= 0.19.
    0.40 catches "a different face", not subtle drift (man/mixed, visibly drifted, scored 0.67).
    Recalibrate from the CSV once there are more real results.

## Sample packshots

`python -m cli.packshots --dry-run` lists the products with `image_source: generated` that have no image
yet, with the estimate. Measured on gpt-image-2.6-sunburst, low, 1024x1536: 664 output tokens, **$0.0205
per image** (gpt-image-2 used 158 tokens, $0.005). Without `--dry-run` it asks for YES and stays within the caps.
All sample products can be removed with `python -m cli.seed_catalog --remove-samples`.

## Sample images

| Folder | What | Git |
|---|---|---|
| `samples/people/` | Full-body photos of test people: standing, facing the camera, head and feet in frame, plain background | **ignored**, never committed |
| `samples/products/` | One image per product, named as in `samples/catalog.yaml` (e.g. `top_women_1.jpg`; `.jpg/.jpeg/.png/.webp` all work) | committed |

Until a product image exists, the UI shows a placeholder. Run `python -m cli.seed_catalog` again to see which images are still missing.

## Layout

```
config/            settings.yaml, slots.yaml
backend/app/       catalog/ (CatalogAdapter, SampleCatalog), outfit/ (slot rules),
                   engines/ (TryOnEngine, MockEngine; OpenAIEngine in M1),
                   storage/ (StorageAdapter, LanStorage), budget/, imaging/, main.py
backend/cli/       seed_catalog.py, smoke_test.py, serve.py (kiosk server, --real / --lan)
backend/tests/     pytest, MockEngine only
frontend/src/      theme/theme.css, i18n/strings.ts, screens/ (one file per kiosk screen),
                   components/ui/ (21st components), hooks/useIdleReset.ts, lib/api.ts
samples/           catalog.yaml, people/ (ignored), products/
data/              (ignored) sqlite, cache, results, usage CSV
```

## QR and privacy (Milestone 4)

**Download page.** The QR code opens `http://<kiosk LAN IP>:8000/r/<token>?l=<kiosk language>` on the
visitor's phone (the backend must run with `--lan`, see above). The page is part of the frontend build
(`frontend/download.html`, strings in `src/i18n/strings.ts`), so **run `npm run build` once** before phones
can open it. It shows the image, **Download photo** (file `try-on-<date>.jpg`), **Share** (where the phone
supports it), when the image will be deleted, and **Delete now**. Expired, deleted and unknown links show
"This link has expired". No analytics and no third-party requests; responses are `no-store`, `noindex`,
`no-referrer`, with a strict Content-Security-Policy. Links are 128-bit random tokens.

**What is kept, and for how long** (`app/privacy.py`):

| Data | Where | Deleted |
| --- | --- | --- |
| Camera photo | `data/captures/` | right after the generation call; crash leftovers after 5 min |
| Result image | `data/results/` | when the link expires (24 h), or at once with **Delete now** |
| Cached results | `data/cache/` | after 24 h |
| Stray result files (crash mid-save) | `data/results/` | after 5 min |

The deletion job runs at server start (crash recovery) and every 10 minutes (`privacy` in
`config/settings.yaml`). The kiosk browser keeps the photo in memory only and drops it once the result is shown.

**Logs.** No image, face or pose data is logged. `data/usage.csv` holds model, tokens, cost, latency and the
face similarity number. The server access log replaces result links with `<token>`, because a link
opens the visitor's image.

**Budget.** `.env`, person photos and all generated images are git-ignored. Real generations are capped
at 5 per run and 20 per day. Each request is cached by an input hash, and its cost goes to `data/usage.csv`.

## Hosting on Vercel (pilot)

The same app can run hosted: each kiosk screen is then just a browser opening the site full-screen,
and the result links are normal HTTPS links that also open on mobile data. Local mode (above) is unchanged.

**What runs where.** Vercel serves the built kiosk page and phone download page (`frontend/dist`) and runs
the FastAPI backend as one Python function (`api/index.py`, settings in `vercel.json`). Nothing is kept on
the function's disk, so a Postgres database (Neon) holds result images (24 h), the photo caps, the usage
log and each screen's camera settings. Tables are created on first use; there is no seeding step.

**Set up (once):**
1. vercel.com -> Add New -> Project -> import `SardorEssketi/clothes-try-on`. Keep the build settings
   (they come from `vercel.json`) and deploy.
2. Project -> Storage -> Create Database -> **Neon** (Postgres), region **Frankfurt** (the function runs in
   `fra1`), connect it to the project. This sets `DATABASE_URL`.
3. Project -> Settings -> Environment Variables:
   - `KIOSK_DEVICES` = `lobby:<key>` (one `code:key` pair per screen, comma-separated). Make each key with
     `py -3.12 -c "import secrets; print(secrets.token_urlsafe(24))"`. Without it no screen can take a photo.
   - `CRON_SECRET` = another random string (the daily clean-up only runs with it).
4. Deployments -> Redeploy, so the variables take effect.
5. On each screen, open once: `https://<project>.vercel.app/?device=lobby&key=<key>`. The browser keeps
   the code and key and removes them from the address bar; afterwards `https://<project>.vercel.app/` is enough.
   Then set the camera in the hidden settings screen (saved per screen).

**Mock until you switch.** The hosted site uses the MockEngine. Real photos need `OPENAI_API_KEY` and
`KIOSK_REAL=1` in the environment variables plus a redeploy; there is no YES prompt on Vercel, so setting
`KIOSK_REAL=1` is the confirmation. Caps: 20 real photos per day (day in `budget.timezone`, Asia/Tashkent);
there is no per-run cap hosted.

**Differences from the local kiosk:**
- Products come from the `products` table, managed by the owner at `/admin` (see the owner guide below);
  photos are in Vercel Blob. The PC kiosk keeps reading `samples/catalog.yaml`.
- Ads play while nobody is in front of a screen (hosted only; see the owner guide).
- Face drift check off: the face models are not in git (OpenCV is not installed on Vercel either).
- Expired results stop opening at once; they are deleted after the next photo or by the daily cron
  (03:00 Tashkent), whichever comes first.
- Vercel's own request logs show result links (`/r/<token>`); the local log redaction cannot reach them.
- Vercel Hobby is for non-commercial use only: fine for demos, use Pro once a store pays.
- The server is in Frankfurt, not Uzbekistan: fine for demos with your own photos. See the research
  report on the data-storage law before real shoppers use it.

**Test hosted mode locally** (port 8001, never against a real :8000): set `KIOSK_MODE=cloud`, `DATABASE_URL`,
`KIOSK_DEVICES`, then `backend\.venv\Scripts\python -m uvicorn api.index:app --port 8001` from the project root.
The hosted tests run on SQLite, and on Postgres too when `KIOSK_PG_TEST_URL` points at a test server.

## Owner guide (hosted)

Everything here is for the hosted site only. The PC kiosk works as before: catalog from
`samples/catalog.yaml`, no ads, no admin panel (`/admin` says so).

**Set up (once), on vercel.com, project `clothes-try-on`:**
1. Storage -> Create -> **Blob** -> create the store -> connect it to `clothes-try-on`, ticking
   **"Add a read-write token env var"**. This adds `BLOB_READ_WRITE_TOKEN`.
2. Settings -> Environment Variables -> add `ADMIN_PASSWORD` (type **Secret**, Production). At least 12
   characters; the panel refuses to start with a shorter one. Changing it later signs everyone out.
3. Deployments -> Redeploy, so both take effect.

**Import the sample products (once, on this PC).** Until then the hosted catalog is empty. From the
project root (already linked with `vercel link`), then from `backend\`:

```
vercel env pull .env.vercel --environment=production
cd backend
.\.venv\Scripts\python -m cli.import_products --dry-run
.\.venv\Scripts\python -m cli.import_products
```

It uploads each product's cleaned photo (from `data/products/`) and its original, and adds the rows in the
catalog's order. Running it again skips products already there. `.env.vercel` is git-ignored; delete it
afterwards. If the pull leaves `DATABASE_URL` or `BLOB_READ_WRITE_TOKEN` empty, copy them from the dashboard
into that file by hand.

**Admin panel: `https://<project>.vercel.app/admin`** (laptop or phone). One password; 5 wrong tries lock
that address out for 15 minutes. A sign-in lasts 12 hours.
- **Products**: filter by category and by who it is for; add, edit, hide/show, delete (asks first; the
  photos are deleted too). New photos are cleaned in the browser: the background is removed around the
  centre of the photo; if it picked the wrong thing, tap the garment on the small photo to point at it,
  or choose "Keep original". The first clean downloads a 6 MB model once (progress bar). Type (e.g.
  "hoodie") is optional and helps the AI place the item.
- **Ads**: add MP4 videos (H.264, up to 100 MB; best 1080 x 1920 portrait) or JPG/PNG/WebP images. Drag
  the grip to change the order. Images show for 8 s unless changed (2 to 300 s); videos play to the end,
  without sound. "All screens" or chosen screens (the codes in `KIOSK_DEVICES`). Preview shows it as on the
  screen. Delete asks first and deletes the file.
- Screens pick up changes within a minute. Products and settings change only while nobody is using a screen.

**How a screen behaves:**
- Nobody in front: the ads play in order, round and round; with no ads it shows "Stand here to try on".
- Somebody stands close (shoulders at least a quarter of the camera picture's width) for 1.5 s, or touches
  the screen: the welcome screen appears.
- After 15 s with nobody seen by the camera and no touch, it goes back to the ads and forgets the outfit,
  the result and its QR. Never while a photo is being made.
- The camera stays on (its picture is not shown during the ads). The check runs in the browser 4 times a
  second; no picture leaves the screen except the photo the visitor takes. If the camera does not work,
  the old 60 s touch timer is used instead.
- Thresholds are in one place: `frontend/src/lib/presence.ts`. Open the screen with `?debug=1`
  (`https://<project>.vercel.app/?debug=1`) to see what the camera check sees: the person's box, the
  shoulder width and the timers.
- Each screen downloads each ad file once and keeps it (browser cache storage), so ads keep playing
  through a short network drop and the Blob transfer allowance is not spent on every loop.

**Kiosk browser.** Muted videos autoplay in Chrome without a click, but start the screen's Chrome with
`--autoplay-policy=no-user-gesture-required` too, so nothing depends on that rule, for example:
`chrome.exe --kiosk --autoplay-policy=no-user-gesture-required https://<project>.vercel.app/`.
Allow the camera for the site once.

**Limits on the free (Hobby) plans:**
- Vercel Blob: 1 GB stored, 10 GB transferred a month, 2,000 advanced operations a month (every upload is
  one or more). A 100 MB video uses a tenth of the storage; ten screens downloading it once is 1 GB of transfer.
- Vercel Hobby is for non-commercial use only: move to Pro before a store pays.

## To review before commercial launch

- **Face drift check (SFace + YuNet, OpenCV Zoo).** Weights are Apache-2.0 (SFace) and MIT (YuNet), but
  OpenCV Zoo does not state what data they were trained on, nor its terms. Have this reviewed.
  Switch off with `quality.face_drift.checker: none`.
- **MediaPipe Pose Landmarker** (framing check): Apache-2.0. Google's model card puts identity recognition and
  surveillance out of scope; the kiosk uses it only to check framing. Keep its licence notice
  (`frontend/public/mediapipe/NOTICE.md`).
- **Background removal**: the PC uses none. The hosted admin uses **MediaPipe MagicTouch** (Apache-2.0,
  `frontend/public/mediapipe/NOTICE.md`), point-based. Automatic models were rejected: rembg's code is MIT but
  its weights are unclear (u2net) or trained on DIS5K, which forbids commercial use (isnet, birefnet, BEN2);
  img.ly is AGPL; BRIA RMBG is non-commercial.
- **MediaPipe usage logging.** The MediaPipe library sends usage statistics (which task, timings; no
  pictures or landmarks) to Google once a minute and has no switch for it. The hosted kiosk blocks it
  with its page policy (`connect-src` in `vercel.json`); the PC kiosk still sends it.
- **Men/Women pre-selection**: not built; the start screen for it was removed (user decision 2026-12-04),
  visitors use the switch in the catalog. No gender model found with clearly commercial-use weights and
  training data.

- **LAN links use plain HTTP.** On the store Wi-Fi, someone watching the network could see a visitor's link
  and image. Use a separate guest network for the kiosk, or move to the cloud storage adapter (HTTPS) before launch.
