#!/usr/bin/env python3
"""Build the static site from src/ into the repository root. The output is committed; GitHub Pages serves it as is.

usage:
  tools/build.py images SRC_DIR     convert SRC_DIR/<name>.png screenshots into assets/img/shots/<name>-<w>.{avif,webp}
                                    and assets/img/shots/<name>.png (needs Pillow, avifenc and cwebp)
  tools/build.py html               assemble the pages from src/ (see html() for the list) (standard library only)

Placeholders in src/*.html:
  {{icons}}  {{footer}}  {{jsonld}} (WebSite and Organization structured data)  {{v}} (cache-busting hash of the CSS and JS)
  {{header:<page>}} (site header; {{current:<page>}} in it marks the link of that page)
  {{faq}}  {{faq_jsonld}}  FAQ section and its FAQPage structured data, from src/partials/faq.json
  {{hero_cta}}  hero buttons (Download first when downloads.json lists a release with images)
  {{downloads}}  the download page body, from downloads.json (written by tools/downloads.py)
  {{frame:<name>|<alt text>|<eager|lazy>|<path shown in the address bar>}}  a screenshot in a browser frame

Every page also gets the Umami analytics script before </head> (ANALYTICS) and Umami event attributes on links to
the download page, the documentation, the package repository and GitHub (tag_events()).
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
# Umami Cloud: one website for boundgate.org, docs.boundgate.org and pkg.boundgate.org (see /privacy/)
ANALYTICS = ('<script defer src="https://cloud.umami.is/script.js" data-website-id="aea9f0e9-55da-4c23-a4ff-88703d5316cd" '
             'data-domains="boundgate.org,docs.boundgate.org,pkg.boundgate.org" data-exclude-search="true" '
             'data-do-not-track="true"></script>')
# link target -> Umami event name, first match wins; links that already carry data-umami-event are left alone
EVENTS = ((re.compile(r"^/download/"), "download-click"),
          (re.compile(r"^https://docs\.boundgate\.org/"), "docs-click"),
          (re.compile(r"^https://pkg\.boundgate\.org/"), "packages-click"),
          (re.compile(r"^https://github\.com/boundgate(/|$)"), "github-click"))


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


def tag_events(s):
    def tag(m):
        a = m.group(0)
        href = re.search(r'\bhref="([^"]*)"', a)
        if not href or "data-umami-event" in a:
            return a
        for pat, name in EVENTS:
            if pat.search(href.group(1)):
                return a[:-1] + f' data-umami-event="{name}">'
        return a
    return re.sub(r"<a\b[^>]*>", tag, s)


def image_type(name):
    """Boundgate-<version>-<type>-amd64.<ext> -> <type> (dvd, vga, serial, nano, vm, packages)"""
    m = re.match(r"Boundgate-[^-]+-([a-z0-9]+)-", name)
    return m.group(1) if m else "other"


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


def size(n):
    return "%d MB" % round(n / 1e6) if n >= 1e6 else "%d kB" % round(n / 1e3)


def load_release():
    path = os.path.join(ROOT, "downloads.json")
    if not os.path.exists(path):
        return None
    return json.load(open(path)).get("release")


def hero_cta(rel):
    docs = ('<a class="btn btn-%s btn-lg" href="https://docs.boundgate.org/">Read the documentation'
            '\n        <svg class="icon" aria-hidden="true"><use href="#i-arrow"/></svg></a>')
    if not rel:
        return (docs % "primary") + '\n      <a class="btn btn-ghost-dark btn-lg" href="/features/">See all features</a>'
    return ('<a class="btn btn-primary btn-lg" href="/download/">Download Boundgate'
            '\n        <svg class="icon" aria-hidden="true"><use href="#i-download"/></svg></a>\n      '
            + (docs % "ghost-dark"))


def downloads_body(rel):
    if not rel:
        return ('<section class="section section-content"><div class="wrap"><p class="section-lead">Installation '
                'images are published with each release on <a class="text-link" '
                'href="https://github.com/boundgate/core/releases">GitHub</a>.</p></div></section>')
    v = esc(rel["version"])
    rows = []
    for f in rel["files"]:
        rows.append(
            '<tr><th scope="row"><a href="%s" data-umami-event="download-click" data-umami-event-image="%s">%s</a><span class="dl-file">%s</span></th><td>%s</td><td>%s</td>'
            '<td><code class="dl-sum">%s</code></td></tr>' % (
                esc(f["url"]), esc(image_type(f["name"])), esc(f["title"]), esc(f["name"]), esc(f["use"]), size(f["size"]), esc(f["sha256"])))
    return """<section class="section section-content" id="images" aria-labelledby="images-title">
  <div class="wrap">
    <header class="section-head">
      <p class="section-bar">Mature release %(v)sM</p>
      <h2 id="images-title">Installation images</h2>
      <p class="section-lead">Boundgate %(v)sM (Mature) for 64-bit x86 (amd64), published %(date)s.
        <a class="text-link" href="%(notes)s">Release notes<svg class="icon" aria-hidden="true"><use href="#i-arrow"/></svg></a></p>
    </header>
    <div class="dl-table-wrap">
    <table class="dl-table">
      <thead><tr><th scope="col">Image</th><th scope="col">For</th><th scope="col">Size</th><th scope="col">SHA-256</th></tr></thead>
      <tbody>
      %(rows)s
      </tbody>
    </table>
    </div>
    <p class="note">The <code>.bz2</code> images are compressed: decompress them before use (<code>bunzip2</code>, or 7-Zip
      on Windows).</p>
    <p class="note">This page lists the Mature release. Every build is published first as a Feature build:
      <a class="text-link" href="https://github.com/boundgate/core/releases" data-umami-event="github-click">Feature
      builds</a>.</p>
  </div>
</section>

<section class="section section-content" id="verify" aria-labelledby="verify-title">
  <div class="wrap">
    <header class="section-head">
      <p class="section-bar">Verify</p>
      <h2 id="verify-title">Check the download before you use it</h2>
      <p class="section-lead"><a class="text-link" href="%(sums)s">SHA256SUMS</a> lists the checksum of every file of the
        release; <a class="text-link" href="%(sig)s">SHA256SUMS.sig</a> is its signature by the Boundgate release key.</p>
    </header>
<pre class="dl-code"><code>curl -LO %(sums)s
curl -LO %(sig)s
curl -LO https://raw.githubusercontent.com/boundgate/core/boundgate/boundgate/ci/release/allowed_signers
ssh-keygen -Y verify -f allowed_signers -I boundgate-release -n file -s SHA256SUMS.sig &lt; SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS</code></pre>
    <p class="note">On macOS use <code>shasum -a 256 -c --ignore-missing SHA256SUMS</code>. The release key is the SSH key
      <code>SHA256:8Ke/huj/F53Tkx/pDu+nwiEdft/1AAn22cEd35JZRk0</code>, listed as &ldquo;Boundgate release signing&rdquo;
      among the <a class="text-link" href="https://api.github.com/users/boundgate/ssh_signing_keys">signing keys of the
      Boundgate account</a>.</p>
  </div>
</section>

<section class="section section-content" id="install" aria-labelledby="install-title">
  <div class="wrap">
    <header class="section-head">
      <p class="section-bar">Install</p>
      <h2 id="install-title">From image to first login</h2>
    </header>
    <ol class="points dl-steps">
      <li class="point"><h3><span class="point-num">1</span>Write the image</h3>
        <p>Write a USB image to the whole stick, for example
        <code>dd if=Boundgate-%(v)s-vga-amd64.img of=/dev/&lt;stick&gt; bs=1M</code>, or attach the ISO as virtual
        media. The virtual machine disk is used as it is.</p></li>
      <li class="point"><h3><span class="point-num">2</span>Run the installer</h3>
        <p>Boot from the medium and log in as <code>installer</code> with password <code>boundgate</code>. Choose UFS or
        ZFS and the target disk. The nano and virtual machine images need no installation.</p></li>
      <li class="point"><h3><span class="point-num">3</span>Sign in</h3>
        <p>The web interface is on <code>https://192.168.1.1</code> on the LAN port. Sign in as <code>root</code> with
        password <code>boundgate</code> and change the password.</p></li>
    </ol>
    <p class="note">Default login: <code>root</code> / <code>boundgate</code> (console, SSH and web interface).
      Firewalls already running Boundgate update from System &gt; Firmware (to Mature releases, unless the
      Feature channel is selected there); the images are for new installations.</p>
  </div>
</section>""" % {"v": v, "date": esc(rel["date"]), "notes": esc(rel["notes"]), "rows": "\n      ".join(rows),
                 "sums": esc(rel["sums"]), "sig": esc(rel["signature"])}


def faq_parts():
    """{{faq}} (the visible FAQ section) and {{faq_jsonld}} (FAQPage structured data with the same text),
    both from src/partials/faq.json"""
    items = json.load(open(os.path.join(ROOT, "src", "partials", "faq.json")))
    rows = "\n".join('      <div><dt>%s</dt><dd>%s</dd></div>' % (esc(i["q"]), i["a"]) for i in items)
    section = """<!-- ================================================================ FAQ -->
<section class="section section-content" id="faq" aria-labelledby="faq-title">
  <div class="wrap">
    <header class="section-head">
      <p class="section-bar">FAQ</p>
      <h2 id="faq-title">Frequently asked questions</h2>
    </header>
    <dl class="feature-list faq">
%s
    </dl>
  </div>
</section>""" % rows
    data = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": i["q"], "acceptedAnswer": {"@type": "Answer", "text": i["a"]}} for i in items]}
    ld = '<script type="application/ld+json">\n%s\n</script>' % json.dumps(data, indent=1, ensure_ascii=False).replace("</", "<\\/")
    return section, ld


def html():
    meta = json.load(open(os.path.join(SHOTS, "shots.json")))
    h = hashlib.sha256()
    for p in ("assets/brand-tokens.css", "assets/css/site.css", "assets/js/site.js"):
        h.update(open(os.path.join(ROOT, p), "rb").read())
    v = h.hexdigest()[:10]
    parts = {k: open(os.path.join(ROOT, "src", "partials", f)).read().strip()
             for k, f in (("icons", "icons.svg"), ("footer", "footer.html"), ("jsonld", "jsonld.html"))}
    header = open(os.path.join(ROOT, "src", "partials", "header.html")).read().strip()
    rel = load_release()
    pages = (("index.html", "index.html"), ("404.html", "404.html"), ("features.html", "features/index.html"),
             ("download.html", "download/index.html"), ("get-started.html", "get-started/index.html"),
             ("hardware.html", "hardware/index.html"), ("privacy.html", "privacy/index.html"))
    for page, out in pages:
        s = open(os.path.join(ROOT, "src", page)).read()
        # {{header:<page>}}: the site header, with the link of the current page marked
        s = re.sub(r"\{\{header:([a-z0-9-]+)\}\}", lambda m: re.sub(
            r"\{\{current:([a-z0-9-]+)\}\}", lambda c: ' class="is-active" aria-current="page"'
            if c.group(1) == m.group(1) else "", header), s)
        faq, faq_ld = faq_parts()
        s = s.replace("{{faq}}", faq).replace("{{faq_jsonld}}", faq_ld)
        s = s.replace("{{hero_cta}}", hero_cta(rel)).replace("{{downloads}}", downloads_body(rel))
        s = re.sub(r"\{\{frame:([^|]+)\|([^|]+)\|([^|]+)\|([^}]+)\}\}",
                   lambda m: frame(meta, m.group(1), m.group(2), m.group(3), m.group(4)), s)
        s = s.replace("{{v}}", v)
        for k, val in parts.items():
            s = s.replace("{{" + k + "}}", val)
        s = tag_events(s).replace("</head>", ANALYTICS + "\n</head>", 1)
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
