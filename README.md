# boundgate.org

Source of the Boundgate website, served by GitHub Pages from the `main` branch (custom domain in `CNAME`).
The committed files are served as they are; there is no build step on GitHub.

| Path | Content |
|---|---|
| `index.html`, `404.html`, `features/`, `get-started/`, `hardware/`, `download/`, `privacy/` | Generated pages (do not edit; edit `src/` and rebuild) |
| `src/` | Page sources and partials (header, icon sprite, footer) |
| `assets/brand-tokens.css` | Shared brand tokens (see below) |
| `assets/css/site.css`, `assets/js/site.js` | Site styles and the small navigation script |
| `assets/img/shots/` | Product screenshots as AVIF, WebP and PNG |
| `assets/fonts/` | Source Sans Pro (SIL Open Font License, unmodified files, licence included) |
| `announcements.xml` | RSS feed read by the firewall dashboard; keep the URL and format |
| `tools/` | Build helpers (`build.py`, `downloads.py`, `og.html`, `render_og.py`) and the site check (`check_site.py`) |
| `sitemap.xml`, `robots.txt` | Search engine files; add new pages to `sitemap.xml` |

## Building

```sh
python3 tools/build.py images DIR   # DIR/<name>.png screenshots (2x) -> assets/img/shots (Pillow, avifenc, cwebp)
python3 tools/build.py html         # src/*.html -> the generated pages
python3 tools/check_site.py         # titles, descriptions, canonicals, links, robots.txt, sitemap.xml (also run in CI)
python3 tools/render_og.py          # tools/og.html -> og-image.png (Playwright, Chromium)
```

## Brand tokens

`assets/brand-tokens.css` defines the colours, font stack, weights, radii, section-bar width, spacing scale
and shadows shared by the website and the documentation theme. The values come from the firewall's slate
theme, so the web interface, the website and the documentation look like one product family:

- navy surfaces (`--bg-navy-*`) from the top bar and side menu;
- the orange accent `--bg-accent` (#C03E14) for primary buttons, links and active states on light
  backgrounds, and `--bg-accent-on-dark` (#EE7A45, 5.2:1 on the navy top bar) for accent text on navy;
- `--bg-section-bar`: the 3 px left accent border of section headers;
- light and dark values, switched with `prefers-color-scheme`.

Other Boundgate web properties should link or copy this file instead of redefining the values.
