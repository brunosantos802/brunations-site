# brunations.com

Personal site of Bruno Santos: a one-screen landing page and a CV styled as a component datasheet, in English and Portuguese.

Plain static HTML, no build step. `site/` is what gets served; every push to `main` is deployed automatically by Cloudflare (Workers Builds, static assets only; config in `wrangler.jsonc`).

```
site/
  index.html        landing (EN)
  cv/index.html     "in construction" placeholder (the CV itself is in drafts/)
  pt/               Portuguese versions
  assets/img/       photos (LART)
  assets/pcb/       3D renders of PCBs
  404.html, favicon.svg, _headers
```

PCB renders go in `site/assets/pcb/<project>/`, one folder per project (e.g. `pcb/esp32-breakout/`). Inside, each board gets a `<board>.glb` (optimised 3D model for the viewer) and a `<board>.webp` (still render, used as poster/fallback), e.g. `pcb/esp32-breakout/board.glb` + `pcb/esp32-breakout/board.webp`. Pages reference them as `/assets/pcb/<project>/<file>`. Keep each file under 25 MiB (Cloudflare's per-asset limit; aim for under ~5 MB). They're cached for a week (`_headers`), so give a changed render a new name rather than overwriting it.

Preview locally: `python3 -m http.server -d site 8000`, then open http://localhost:8000.

Design and code made with AI assistance (Claude); content, photos and decisions by Bruno. `mockup/` holds the original design canvas files and `build_from_mockup.py` the one-off script that turned them into `site/`.
