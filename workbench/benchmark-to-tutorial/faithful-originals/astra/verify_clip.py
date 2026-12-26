"""Validate that the encoded silent excerpt has exactly the intended original render frames."""
from pathlib import Path
from PIL import Image
import hashlib
import json
import numpy as np
import subprocess

root = Path(__file__).resolve().parent
clip = root / "astra-6.2-original-tour-excerpt.mp4"
receipt = json.loads((root / "clip/receipt.json").read_text())
probe = json.loads((root / "clip/ffprobe.json").read_text())
streams = probe["streams"]
assert len(streams) == 1 and streams[0]["codec_type"] == "video"
assert [streams[0]["width"], streams[0]["height"]] == [640, 360]
assert streams[0]["nb_frames"] == "24" and streams[0]["r_frame_rate"] == "8/1"
assert float(probe["format"]["duration"]) == 3.0
assert len(receipt["events"]) == 24
assert not receipt["blocked"] and not receipt["errors"] and not receipt["audioConstructions"]
decoded = subprocess.run(["ffmpeg", "-v", "error", "-i", str(clip), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], check=True, capture_output=True).stdout
frames = np.frombuffer(decoded, np.uint8).reshape(24, 360, 640, 3)
errors = []
for k, event in enumerate(receipt["events"]):
    original = root / "clip" / event["file"]
    assert hashlib.sha256(original.read_bytes()).hexdigest() == event["sha256"]
    assert event["index"] == 580 + k
    expected = np.array(Image.open(original).convert("RGB"))
    errors.append(float(np.abs(expected.astype(np.int16)-frames[k]).mean()))
assert max(errors) < 5
changes = [float(np.abs(a.astype(np.int16)-b).mean()) for a,b in zip(frames, frames[1:])]
assert min(changes) > 0
summary = {"out": clip.name, "sha256": hashlib.sha256(clip.read_bytes()).hexdigest(),
    "bytes": clip.stat().st_size, "decodedFrames": len(frames), "height": 360, "width": 640,
    "clipSeconds": 3.0, "fps": 8, "audioStreams": 0, "originalTourSeconds": [72.5,75.375],
    "maxOriginalDecodeMAE": max(errors), "minimumConsecutiveFrameMAE": min(changes),
    "oracle": "Compare encoded decoded frames to each independently captured original browser PNG"}
(root / "clip/verification.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary))
