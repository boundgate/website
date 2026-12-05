#!/usr/bin/env python3
"""Write downloads.json: the Mature release of Boundgate with installer images (GitHub Releases of boundgate/core).

usage: tools/downloads.py [OUT]     (default: downloads.json in the repository root)

Reads the public releases API (GITHUB_TOKEN is used when set, for the rate limit) and the release's
SHA256SUMS, so the site carries the checksums itself and the browser makes no third-party requests.
A release counts when it is a Mature release (a full release; Feature builds are pre-releases and not listed
here) published by the boundgate account
or the release workflow, and has every image, SHA256SUMS and SHA256SUMS.sig. Exit 0 also when nothing changed.
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "boundgate/core"
API = "https://api.github.com/repos/%s/releases?per_page=30" % REPO
PUBLISHERS = {"boundgate", "github-actions[bot]"}
KINDS = [
    ("dvd", "dvd-amd64.iso.bz2", "ISO installer",
     "Installer and live system for DVD or virtual media (UEFI and BIOS), VGA and serial console (115200 baud)."),
    ("vga", "vga-amd64.img.bz2", "USB installer (VGA)",
     "Installer and live system for a USB stick (UEFI and BIOS), VGA and serial console (115200 baud)."),
    ("serial", "serial-amd64.img.bz2", "USB installer (serial)",
     "Installer and live system for a USB stick (UEFI and BIOS), serial console at 115200 baud."),
    ("nano", "nano-amd64.img.bz2", "Preinstalled (nano)",
     "Ready-to-run system for a USB stick, SD/CF card or SSD; grows to the size of the medium on first boot. "
     "Serial console with VGA as second console."),
    ("vm", "vm-amd64.qcow2", "Virtual machine disk",
     "Preinstalled qcow2 disk (20 GB, UEFI and BIOS) for KVM-based and other hypervisors."),
]


def get(url, raw=False):
    headers = {"Accept": "application/octet-stream" if raw else "application/vnd.github+json",
               "User-Agent": "boundgate-website-build"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as resp:
        data = resp.read()
    return data if raw else json.loads(data)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "downloads.json")
    result = {"release": None}
    # newest version first (a build promoted to the Mature release keeps its version and publication date)
    for rel in sorted(get(API), key=lambda r: r.get("tag_name") or "", reverse=True):
        if rel.get("draft") or rel.get("prerelease"):
            continue
        if not re.fullmatch(r"v\d{4}\.\d{2}\.\d{6}", rel.get("tag_name", "")):
            continue
        if rel.get("author", {}).get("login") not in PUBLISHERS:
            continue
        version = rel["tag_name"][1:]
        assets = {a["name"]: a for a in rel.get("assets", [])}
        names = ["Boundgate-%s-%s" % (version, suffix) for _, suffix, _, _ in KINDS]
        if not all(n in assets for n in names + ["SHA256SUMS", "SHA256SUMS.sig"]):
            continue
        sums = {}
        for line in get(assets["SHA256SUMS"]["url"], raw=True).decode().splitlines():
            m = re.fullmatch(r"([0-9a-f]{64}) [ *]?(\S+)", line.strip())
            if m:
                sums[m.group(2)] = m.group(1)
        files = []
        for (kind, suffix, title, use) in KINDS:
            name = "Boundgate-%s-%s" % (version, suffix)
            if name not in sums:
                break
            files.append({"kind": kind, "title": title, "use": use, "name": name, "size": assets[name]["size"],
                          "url": assets[name]["browser_download_url"], "sha256": sums[name]})
        else:
            pkgs = "Boundgate-%s-packages-amd64.tar" % version
            if pkgs in assets and pkgs in sums:
                files.append({"kind": "packages", "title": "Packages archive",
                              "use": "The packages of this release. Firewalls install them from the signed package "
                                     "repository; the archive is for offline use and reference.",
                              "name": pkgs, "size": assets[pkgs]["size"],
                              "url": assets[pkgs]["browser_download_url"], "sha256": sums[pkgs]})
            result = {"release": {
                "version": version,
                "tag": rel["tag_name"],
                "date": rel["published_at"][:10],
                "notes": rel["html_url"],
                "sums": assets["SHA256SUMS"]["browser_download_url"],
                "signature": assets["SHA256SUMS.sig"]["browser_download_url"],
                "packages": assets[pkgs]["browser_download_url"] if pkgs in assets else None,
                "files": files,
            }}
            break
    text = json.dumps(result, indent=1, sort_keys=True) + "\n"
    old = open(out).read() if os.path.exists(out) else ""
    if text != old:
        with open(out, "w") as fh:
            fh.write(text)
        print("updated", out, result["release"]["version"] if result["release"] else "(no release with images)")
    else:
        print("unchanged", out)


if __name__ == "__main__":
    main()
