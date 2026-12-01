#!/usr/bin/env python3
"""Build the static site from src/ into the repository root. The output is committed; GitHub Pages serves it as is.

usage:
  tools/build.py images SRC_DIR     convert SRC_DIR/<name>.png screenshots into assets/img/shots/<name>-<w>.{avif,webp}
                                    and assets/img/shots/<name>.png (needs Pillow, avifenc and cwebp)
  tools/build.py html               assemble index.html, 404.html and features/index.html from src/ (standard library only)

Placeholders in src/*.html:
  {{icons}}  {{footer}}  {{v}} (cache-busting hash of the CSS and JS)  {{header:<page>}} (site header)
  {{frame:<name>|<alt text>|<eager|lazy>|<path shown in the address bar>}}  a screenshot in a browser frame
"""
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "assets", "img", "shots")
WIDTHS = (800, 1600, 2400)
HOST = "boundgate.example.com"


def images(src):
    from PIL import Image
    os.makedirs(SHOTS, exist_ok=True)
    meta = {}
    for fn in sorted(os.listdir(src)):
        if not fn.endswith(".png"):
            continue
        name = fn[:-4]
        im = Image.open(os.path.join(src, fn)).convert("RGB")
        w0, h0 = im.size
        widths = [w for w in WIDTHS if w < w0] + [min(w0, WIDTHS[-1])]
        widths = sorted(set(widths))
        for w in widths:
            h = round(h0 * w / w0)
            tmp = os.path.join(SHOTS, f".{name}-{w}.png")
            im.resize((w, h), Image.LANCZOS).save(tmp)
            subprocess.run(["cwebp", "-quiet", "-q", "82", "-m", "6", tmp, "-o",
                            os.path.join(SHOTS, f"{name}-{w}.webp")], check=True)
            subprocess.run(["avifenc", "-q", "60", "-s", "4", "--jobs", "4", tmp,
                            os.path.join(SHOTS, f"{name}-{w}.avif")], check=True, stdout=subprocess.DEVNULL)
            os.remove(tmp)
        # PNG fallback for browsers without WebP/AVIF: 1600 px, palette-reduced
        fw = min(w0, 1600)
        fb = im.resize((fw, round(h0 * fw / w0)), Image.LANCZOS)
        fb.quantize(colors=256, method=Image.MEDIANCUT, dither=Image.NONE).save(
            os.path.join(SHOTS, f"{name}.png"), optimize=True)
        meta[name] = {"w": w0, "h": h0, "widths": widths}
        print(name, w0, h0, widths)
    old = {}
    mpath = os.path.join(SHOTS, "shots.json")
    if os.path.exists(mpath):
        old = json.load(open(mpath))
    old.update(meta)
    json.dump(old, open(mpath, "w"), indent=1, sort_keys=True)


def frame(meta, name, alt, loading, path):
    m = meta[name]
    sizes = "(min-width: 1240px) 1160px, 94vw" if loading == "eager" else "(min-width: 1240px) 760px, (min-width: 900px) 62vw, 94vw"
    srcs = []
    for ext in ("avif", "webp"):
        ss = ", ".join(f"/assets/img/shots/{name}-{w}.{ext} {w}w" for w in m["widths"])
        srcs.append(f'<source type="image/{ext}" srcset="{ss}" sizes="{sizes}">')
    fw = min(m["w"], 1600)
    fh = round(m["h"] * fw / m["w"])
    extra = ' fetchpriority="high"' if loading == "eager" else ' loading="lazy"'
    css_w = m["w"] // 2  # sources are taken at device scale 2
    return (f'<figure class="frame{" frame-hero" if loading == "eager" else ""}" style="max-width: {css_w}px">'
            f'<div class="frame-bar" aria-hidden="true"><span class="frame-dots"><i></i><i></i><i></i></span>'
            f'<span class="frame-url"><svg class="icon"><use href="#i-lock"/></svg>{HOST}{path}</span></div>'
            f'<picture>{"".join(srcs)}<img src="/assets/img/shots/{name}.png" width="{fw}" height="{fh}" '
            f'alt="{alt}" decoding="async"{extra}></picture></figure>')


def html():
    meta = json.load(open(os.path.join(SHOTS, "shots.json")))
    h = hashlib.sha256()
    for p in ("assets/brand-tokens.css", "assets/css/site.css", "assets/js/site.js"):
        h.update(open(os.path.join(ROOT, p), "rb").read())
    v = h.hexdigest()[:10]
    parts = {k: open(os.path.join(ROOT, "src", "partials", f)).read().strip()
             for k, f in (("icons", "icons.svg"), ("footer", "footer.html"))}
    header = open(os.path.join(ROOT, "src", "partials", "header.html")).read().strip()
    for page, out in (("index.html", "index.html"), ("404.html", "404.html"), ("features.html", "features/index.html")):
        s = open(os.path.join(ROOT, "src", page)).read()
        # {{header:<page>}}: the site header; on the home page the section links stay in-page
        s = re.sub(r"\{\{header:([a-z0-9]+)\}\}", lambda m: header.replace(
            "{{base}}", "" if m.group(1) == "index" else "/").replace(
            "{{features_current}}", ' class="is-active" aria-current="page"' if m.group(1) == "features" else ""), s)
        s = re.sub(r"\{\{frame:([^|]+)\|([^|]+)\|([^|]+)\|([^}]+)\}\}",
                   lambda m: frame(meta, m.group(1), m.group(2), m.group(3), m.group(4)), s)
        s = s.replace("{{v}}", v)
        for k, val in parts.items():
            s = s.replace("{{" + k + "}}", val)
        left = re.findall(r"\{\{[^}]*\}\}", s)
        if left:
            sys.exit(f"{page}: unresolved {left}")
        os.makedirs(os.path.dirname(os.path.join(ROOT, out)), exist_ok=True)
        open(os.path.join(ROOT, out), "w").write(s)
        print("wrote", out)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "images":
        images(sys.argv[2])
    elif len(sys.argv) == 2 and sys.argv[1] == "html":
        html()
    else:
        sys.exit(__doc__)
