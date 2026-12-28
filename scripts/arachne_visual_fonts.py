#!/usr/bin/env python3
"""Prepare the exact V8 CJK fonts once per run; verify again on every consumer."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# The same upstream release commits and digests used by both native renderers.
FONTS = (
    ("523d033d6cb47f4a80c58a35753646f5c3608a78", "Sans", "NotoSansCJKsc-Regular.otf", "Noto Sans CJK SC Regular", "2c76254f6fc379fddfce0a7e84fb5385bb135d3e399294f6eeb6680d0365b74b"),
    ("523d033d6cb47f4a80c58a35753646f5c3608a78", "Sans", "NotoSansCJKsc-Bold.otf", "Noto Sans CJK SC Bold", "b5f0d1a190a7f9b43c310a8850630af12553df32c4c050543f9059732d9b4c0a"),
    ("9b0f1436e455d902de067a2501422e5dc71ad16b", "Serif", "NotoSerifCJKsc-Regular.otf", "Noto Serif CJK SC Regular", "2a2eae2628df83556c54018c41e20fa532c1b862c5256ae8b3f23feb918d12ca"),
)
MAX_BYTES = 64 * 1024 * 1024
BACKOFF = (3, 10, 25, 45)
LICENSE = Path(__file__).with_name("arachne_visual_fonts.OFL.txt")


def _verify_bytes(data, digest, name):
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Font SHA-256 mismatch: {name}")


def _request(url):
    request = Request(url, headers={
        "Accept": "application/vnd.github.raw+json",
        "User-Agent": "BAMS-native-render-fonts",
    })
    with urlopen(request, timeout=45) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Pinned font exceeds size bound")
    return data


def _download(font):
    ref, family, filename, _, digest = font
    path = f"{family}/OTF/SimplifiedChinese/{filename}"
    urls = (f"https://raw.githubusercontent.com/notofonts/noto-cjk/{ref}/{path}",
            f"https://api.github.com/repos/notofonts/noto-cjk/contents/{path}?ref={ref}")
    for attempt in range(len(BACKOFF) + 1):
        for url in urls:
            try:
                data = _request(url)
            except HTTPError as exc:
                if exc.code not in (403, 408, 429, 500, 502, 503, 504):
                    raise
                error = exc
            except (URLError, TimeoutError, ConnectionError) as exc:
                error = exc
            else:
                # Neither transport is trusted without the original digest.
                _verify_bytes(data, digest, filename)
                return data
            print(f"Font transport failed for {filename}: {error}", file=sys.stderr)
        if attempt < len(BACKOFF):
            time.sleep(BACKOFF[attempt])
    raise RuntimeError(f"Could not fetch pinned font: {filename}") from error


def verify(directory):
    result = []
    for _, _, filename, label, digest in FONTS:
        path = directory / filename
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_BYTES:
            raise ValueError(f"Missing or invalid font: {filename}")
        _verify_bytes(path.read_bytes(), digest, filename)
        result.append({"file": filename, "label": label, "sha256": digest})
    notice = directory / LICENSE.name
    if not notice.is_file() or notice.is_symlink() or notice.read_text(encoding="utf-8") != LICENSE.read_text(encoding="utf-8"):
        raise ValueError("Missing or incorrect OFL notice")
    return result


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for font in FONTS:
        filename = font[2]
        path = directory / filename
        # Use existing verified bytes only; never accept an altered cached file.
        if path.exists():
            _verify_bytes(path.read_bytes(), font[4], filename)
        else:
            path.write_bytes(_download(font))
    (directory / LICENSE.name).write_text(LICENSE.read_text(encoding="utf-8"), encoding="utf-8")
    return verify(directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "verify"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = (prepare if args.action == "prepare" else verify)(args.directory)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
