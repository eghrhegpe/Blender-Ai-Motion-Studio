"""Derive source-lesson thumbnails from the exact JPEG embedded by the reviewed adapter.

A source preview is neither a film poster nor a new drawing.  The full JPEG
bytes, page, source lines and dimensions are rederived before public mirroring.
"""
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import struct

NAME = "preview.jpg"
# Select actual, semantically meaningful render states, not a separate scene or
# the final animation state. Their full frames remain intact on the card.
SPECS = {
    "opus-park": ("park.html", "rows", "gen/models.mjs", {"name": "cabana", "title": "凉亭"},
                  "凉亭代表件 · 实际体素构造图册", "晴空水上乐园：凉亭代表件的教学渲染，非完整乐园"),
    "opus-atelier": ("lesson.html", "frames", "src/scene/starglobe.js",
                     {"name": "instruments", "title": "六分仪", "kind": "geometry", "animation": False},
                     "观星球与观测仪器 · 完成构造状态", "秋庭观星画室：观星球与观测仪器的教学渲染，非完整画室"),
}


def jpeg_size(data):
    """Read an SOF marker without image libraries on the Pages verifier."""
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("source preview requires a JPEG frame")
    pos = 2
    while pos < len(data):
        if data[pos] != 0xff:
            break
        while pos < len(data) and data[pos] == 0xff:
            pos += 1
        if pos >= len(data):
            break
        marker = data[pos]
        pos += 1
        if marker == 0xda or pos + 2 > len(data):
            break
        length = int.from_bytes(data[pos:pos+2], "big")
        if length < 2 or pos + length > len(data):
            break
        if marker in (0xc0, 0xc1, 0xc2) and length >= 8:
            height, width = struct.unpack(">HH", data[pos+3:pos+7])
            if width and height:
                return width, height
            break
        pos += length
    raise ValueError("source preview JPEG has no valid frame dimensions")


def extract(cid, folder, course):
    """Return the exact source JPEG and auditable provenance; never resize or draw."""
    page_name, variable, source_path, selector, label, alt = SPECS[cid]
    raw = (Path(folder) / page_name).read_bytes()
    text = raw.decode("utf-8")
    marker = f"const {variable}="
    if text.count(marker) != 1:
        raise ValueError("source preview data declaration is missing or ambiguous")
    payload = text.split(marker, 1)[1]
    rows, end = json.JSONDecoder().raw_decode(payload)
    if not isinstance(rows, list) or not payload[end:].lstrip().startswith(";"):
        raise ValueError("source preview payload does not match the reviewed adapter")
    selected = [(i, row) for i, row in enumerate(rows)
                if isinstance(row, dict) and all(row.get(k) == v for k, v in selector.items())]
    if len(selected) != 1:
        raise ValueError("source preview render state missing or ambiguous")
    index, row = selected[0]
    pages = [page for page in course["pages"] if page["file"] == page_name]
    fields = ("title", "line", "end")
    if (len(pages) != 1 or len(pages[0]["steps"]) != len(rows)
            or not isinstance(pages[0]["steps"][index], dict)
            or any(pages[0]["steps"][index].get(k) != row.get(k) for k in fields)
            or not all(type(row.get(k)) is int and row[k] > 0 for k in ("line", "end"))
            or row["line"] > row["end"]):
        raise ValueError("source preview does not match a declared lesson step")
    uri = row.get("image")
    prefix = "data:image/jpeg;base64,"
    if not isinstance(uri, str) or not uri.startswith(prefix):
        raise ValueError("source preview must be the adapter's rendered JPEG")
    image = b64decode(uri[len(prefix):], validate=True)
    width, height = jpeg_size(image)
    manifest = json.loads((Path(folder) / "source.json").read_text(encoding="utf-8"))
    proof = {"schema": "bams-source-preview-v1", "file": NAME, "page": page_name,
             "step": index + 1, "field": "image",
             "sourcePath": source_path, "sourceSha256": manifest["files"][source_path]["sha256"],
             "sourceLines": [row["line"], row["end"]],
             "pageSha256": sha256(raw).hexdigest(), "sha256": sha256(image).hexdigest(),
             "width": width, "height": height, "label": label, "alt": alt}
    return image, proof


def build(cid, folder, course):
    image, proof = extract(cid, folder, course)
    (Path(folder) / NAME).write_bytes(image)
    course["preview"] = proof


def verify(cid, folder, course):
    image, proof = extract(cid, folder, course)
    if (Path(folder) / NAME).read_bytes() != image or course.get("preview") != proof:
        raise ValueError("source preview bytes or provenance differ from rendered lesson")
    return proof
