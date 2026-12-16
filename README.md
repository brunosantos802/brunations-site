# brunations.com

Personal site of Bruno Santos: a one-screen landing page and a CV styled as a component datasheet, in English and Portuguese.

Plain static HTML, no build step. `site/` is what gets served; every push to `main` is deployed automatically by Cloudflare (Workers Builds, static assets only; config in `wrangler.jsonc`).

```
site/
  index.html        landing (EN)
  cv/index.html     CV / datasheet (EN)
  pt/               Portuguese versions
  assets/img/       photos (LART)
  404.html, favicon.svg, _headers
```

Preview locally: `python3 -m http.server -d site 8000`, then open http://localhost:8000.

Design and code made with AI assistance (Claude); content, photos and decisions by Bruno. `mockup/` holds the original design canvas files and `build_from_mockup.py` the one-off script that turned them into `site/`.
