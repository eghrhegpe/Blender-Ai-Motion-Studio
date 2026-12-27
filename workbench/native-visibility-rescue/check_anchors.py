#!/usr/bin/env python3
"""Diagnose native screen anchors against exact source-prefix ray hits.

This is a read-only audit of an already verified source plan and an existing
native probe. It does not invoke Arachne, choose an anchor, or certify a render.
The source bundle and teaching plan are validated with the repository helpers;
anchor pixels and first hits are then checked independently here. Cross-view
results reproject an anchor into another measured camera and are diagnostic
only because normalized screen anchors are camera-dependent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import sys
from typing import Any, Iterable

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from arachne_director_plan import verify_teaching_plan  # noqa: E402
from arachne_glb_bounds import verified_document  # noqa: E402
from arachne_v8_bundle import sha, source  # noqa: E402
from arachne_visibility_proof import PrefixRaycast, source_meshes  # noqa: E402


ANCHOR_METHOD = "chapter-view-pixel-first-hit-v1"
CATEGORY_PRIORITY = (
    "missing-frame",
    "invalid-camera",
    "invalid-anchor",
    "missing-anchor",
    "transparent-anchor",
    "wrong-target",
    "no-first-hit",
    "hit",
)
TRUE_CATEGORY = "hit"
CENTER_TOLERANCE = 1e-5
ALPHA_THRESHOLD = 250


class AuditError(ValueError):
    """A plan, source, or probe binding failed validation."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AuditError(message)


def load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AuditError(f"cannot read JSON {path}: {exc}") from exc
    require(isinstance(value, dict), f"JSON object required: {path}")
    return value


def finite_number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def finite_vector(value: Any, length: int = 3) -> bool:
    return (
        isinstance(value, list)
        and len(value) == length
        and all(finite_number(item) for item in value)
    )


def close_number(left: Any, right: Any, tolerance: float = 1e-8) -> bool:
    return (
        finite_number(left)
        and finite_number(right)
        and abs(float(left) - float(right)) <= tolerance
    )


def close_vector(left: Any, right: Any, tolerance: float = 1e-8) -> bool:
    return (
        finite_vector(left)
        and finite_vector(right)
        and all(close_number(a, b, tolerance) for a, b in zip(left, right))
    )


def parse_steps(value: str | None) -> list[int] | None:
    if value is None:
        return None
    try:
        steps = [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as exc:
        raise AuditError("--steps must be a comma-separated integer list") from exc
    require(steps and len(steps) == len(set(steps)), "--steps must be nonempty and unique")
    require(all(step > 0 for step in steps), "--steps values must be positive")
    return steps


def _png_header(path: Path) -> tuple[int, int, int, str]:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise AuditError(f"cannot read PNG {path}: {exc}") from exc
    require(
        len(payload) >= 33
        and payload[:8] == b"\x89PNG\r\n\x1a\n"
        and payload[12:16] == b"IHDR",
        f"invalid PNG header: {path}",
    )
    width, height = (int(value) for value in np.frombuffer(payload[16:24], dtype=">u4"))
    color_type = payload[25]
    require(width > 0 and height > 0, f"invalid PNG dimensions: {path}")
    require(color_type == 6, f"native probe PNG must be RGBA: {path}")
    return width, height, color_type, hashlib.sha256(payload).hexdigest()


def _rgba(path: Path) -> np.ndarray:
    """Decode the untouched probe PNG to an HxWx4 uint8 array."""
    try:
        from PIL import Image

        with Image.open(path) as image:
            require(image.mode == "RGBA", f"probe PNG is not RGBA: {path}")
            return np.asarray(image, dtype=np.uint8).copy()
    except ImportError as exc:
        raise AuditError("Pillow is required to read native anchor pixels") from exc
    except OSError as exc:
        raise AuditError(f"cannot decode PNG {path}: {exc}") from exc


def _camera_problem(camera: Any) -> str | None:
    if not isinstance(camera, dict):
        return "actualCamera missing"
    if camera.get("projection") != "perspective":
        return "actualCamera projection is not perspective"
    if not finite_vector(camera.get("eye")):
        return "actualCamera.eye is invalid"
    if not finite_vector(camera.get("target")):
        return "actualCamera.target is invalid"
    if not finite_vector(camera.get("up")):
        return "actualCamera.up is invalid"
    fov = camera.get("fov")
    if not finite_number(fov) or not 0 < fov < 180:
        return "actualCamera.fov is invalid"
    eye = np.asarray(camera["eye"], dtype=np.float64)
    target = np.asarray(camera["target"], dtype=np.float64)
    up = np.asarray(camera["up"], dtype=np.float64)
    forward = target - eye
    if np.linalg.norm(forward) <= 1e-12:
        return "actualCamera eye and target coincide"
    if np.linalg.norm(up) <= 1e-12 or np.linalg.norm(np.cross(forward, up)) <= 1e-12:
        return "actualCamera up is degenerate"
    return None


def ray_direction(camera: dict[str, Any], anchor: list[float], width: int, height: int) -> np.ndarray:
    """Build the normalized screen ray for an RGBA corner-normalized anchor."""
    eye = np.asarray(camera["eye"], dtype=np.float64)
    forward = np.asarray(camera["target"], dtype=np.float64) - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, np.asarray(camera["up"], dtype=np.float64))
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    tangent = math.tan(math.radians(float(camera["fov"]) / 2))
    ndc_x = 2 * float(anchor[0]) - 1
    ndc_y = 1 - 2 * float(anchor[1])
    direction = (
        forward
        + ndc_x * tangent * (width / height) * right
        + ndc_y * tangent * up
    )
    return direction / np.linalg.norm(direction)


def _anchor_pixel(anchor: list[float], width: int, height: int) -> dict[str, Any]:
    center_x = anchor[0] * width - 0.5
    center_y = anchor[1] * height - 0.5
    index_x = min(width - 1, max(0, math.floor(anchor[0] * width)))
    index_y = min(height - 1, max(0, math.floor(anchor[1] * height)))
    return {
        "center": [center_x, center_y],
        "index": [index_x, index_y],
        "halfPixelCenterOffset": [abs(center_x - round(center_x)), abs(center_y - round(center_y))],
        "isHalfPixelCenter": abs(center_x - round(center_x)) <= CENTER_TOLERANCE
        and abs(center_y - round(center_y)) <= CENTER_TOLERANCE,
    }


def _anchor_problem(anchor: Any) -> str | None:
    """Return the shared validation reason for a normalized screen anchor."""
    if anchor is None:
        return "screenAnchor is null"
    if (
        not finite_vector(anchor, 2)
        or not 0 <= anchor[0] <= 1
        or not 0 <= anchor[1] <= 1
    ):
        return "screenAnchor must contain two finite normalized coordinates"
    return None


def _safe_region(region: Any, width: int, height: int) -> list[float]:
    if region is None:
        return [0.0, height * 80 / 720, float(width), height * 666 / 720]
    require(
        isinstance(region, list)
        and len(region) == 4
        and all(finite_number(value) for value in region),
        "native popup region is invalid",
    )
    left, top, right, bottom = (float(value) for value in region)
    require(0 <= left < right <= width and 0 <= top < bottom <= height, "native popup region is outside the image")
    return [left, top, right, bottom]


def _margins(center: list[float], region: list[float]) -> dict[str, float | bool]:
    left, top, right, bottom = region
    x, y = center
    result = {
        "left": x - left,
        "right": right - x,
        "top": y - top,
        "bottom": bottom - y,
    }
    result["inside"] = all(value >= 0 for key, value in result.items() if key != "inside")
    return result


def classify_anchor(
    step: int,
    camera: Any,
    anchor: Any,
    alpha: int | None,
    raycast: PrefixRaycast,
    width: int,
    height: int,
    region: list[float],
) -> dict[str, Any]:
    """Classify one selected row without consulting its native anchor claim."""
    result: dict[str, Any] = {"category": None, "reason": None, "firstHitStep": None}
    camera_error = _camera_problem(camera)
    if camera_error:
        result.update(category="invalid-camera", reason=camera_error)
        return result
    anchor_error = _anchor_problem(anchor)
    if anchor_error:
        category = "missing-anchor" if anchor is None else "invalid-anchor"
        result.update(category=category, reason=anchor_error)
        return result
    pixel = _anchor_pixel(anchor, width, height)
    result.update(pixel=pixel, safeRegion=region, margins=_margins(pixel["center"], region), alpha=alpha)
    if type(alpha) is not int or not 0 <= alpha <= 255:
        result.update(category="missing-frame", reason="native pixel alpha could not be read")
        return result
    if alpha < ALPHA_THRESHOLD:
        result.update(
            category="transparent-anchor",
            reason=f"raw native alpha {alpha} is below opacity threshold {ALPHA_THRESHOLD}",
        )
        return result
    direction = ray_direction(camera, anchor, width, height)
    try:
        hit = raycast.first_hit(np.asarray(camera["eye"], dtype=np.float64), direction, step)
    except (ValueError, TypeError, RuntimeError) as exc:
        result.update(category="invalid-camera", reason=f"exact-prefix ray failed: {exc}")
        return result
    result["firstHitStep"] = hit
    if hit is None:
        result.update(category="no-first-hit", reason=f"ray finds no source-prefix front face at step {step}")
    elif hit != step:
        result.update(category="wrong-target", reason=f"ray hits source step {hit}; selected target is {step}")
    else:
        result.update(category="hit", reason=f"ray first hits selected source step {step}")
    return result


def _plan_row(plan: dict[str, Any], output_frame: int) -> dict[str, Any]:
    rows = [row for row in plan.get("frames", []) if row.get("frame") == output_frame]
    require(rows, f"camera plan has no output frame {output_frame}")
    require(len(rows) == 1, f"camera plan output frame {output_frame} is not unique")
    return rows[0]


def validate_manifest_binding(
    manifest: dict[str, Any],
    plan: dict[str, Any],
    plan_path: Path,
    source_data: dict[str, Any],
    source_proof: dict[str, Any],
    digests: dict[str, Any],
    total_steps: int,
) -> tuple[list[int], int, int]:
    require(manifest.get("schema") == "arachne-native-anchor-probe-v1", "unsupported probe manifest schema")
    require(manifest.get("renderer") == "arachne-native-v8" and manifest.get("status") == "passed", "probe is not a passed native V8 capture")
    require(manifest.get("source") == digests, "probe source digest binding mismatch")
    require(manifest.get("totalSteps") == total_steps, "probe totalSteps mismatch")
    require(manifest.get("totalParts") == len(source_data["steps"]), "probe totalParts mismatch")
    require(manifest.get("cameraPlanSHA256") == sha(plan_path), "probe camera plan digest mismatch")
    require(manifest.get("cameraPlanStepsSHA256") == source_proof["stepsSha256"], "probe camera plan steps digest mismatch")
    width, height = manifest.get("width"), manifest.get("height")
    require(type(width) is int and width > 0 and type(height) is int and height > 0, "probe dimensions are invalid")
    expected_range = {"start": plan["sourceStart"], "end": plan["sourceStart"] + plan["sourceStepCount"] - 1}
    require(manifest.get("range") == expected_range, "probe range differs from camera plan")
    probe_frames = manifest.get("probeFrames")
    rows = manifest.get("frames")
    require(isinstance(probe_frames, list) and probe_frames and all(type(value) is int and value > 0 for value in probe_frames), "probeFrames is invalid")
    require(probe_frames == sorted(set(probe_frames)), "probeFrames must be unique and ordered")
    require(isinstance(rows, list) and len(rows) == len(probe_frames), "probe frame rows do not match probeFrames")
    require(len({row.get("step") for row in rows if isinstance(row, dict)}) == len(rows), "probe source steps must be unique")
    require(len({row.get("outputFrame") for row in rows if isinstance(row, dict)}) == len(rows), "probe output frames must be unique")
    for index, (row, output_frame) in enumerate(zip(rows, probe_frames)):
        require(isinstance(row, dict), f"probe row {index} is invalid")
        require(row.get("outputFrame") == output_frame, f"probe outputFrame mismatch at index {index}")
        require(_frame_number(row.get("file"), output_frame + 1), f"probe file identity mismatch at output frame {output_frame}")
        require(row.get("probeNativeFile") == f"frames/probe-native-{output_frame + 1:06d}.png", f"probe-native file identity mismatch at output frame {output_frame}")
        step = row.get("step")
        require(type(step) is int and expected_range["start"] <= step <= expected_range["end"], f"probe source step out of range at index {index}")
        plan_row = _plan_row(plan, output_frame)
        require(plan_row.get("sourceStep") == step, f"probe source step differs from plan at output frame {output_frame}")
        # The native probe manifest deliberately omits the teaching-plan mode.
        # Source-step, output-frame, camera, and pixel identity are the binding
        # fields that can be checked across these two independently produced
        # artifacts; a missing diagnostic label is not evidence of drift.
        actual = row.get("actualCamera")
        planned = plan_row.get("camera")
        require(isinstance(actual, dict) and isinstance(planned, dict), f"camera missing at output frame {output_frame}")
        for key in ("projection", "fov"):
            require(actual.get(key) == planned.get(key), f"actualCamera.{key} differs from plan at output frame {output_frame}")
        for key in ("eye", "target", "up"):
            require(close_vector(actual.get(key), planned.get(key)), f"actualCamera.{key} differs from plan at output frame {output_frame}")
        if "screenAnchor" in plan_row:
            require(row.get("screenAnchor") == plan_row.get("screenAnchor"), f"screenAnchor differs from plan at output frame {output_frame}")
        if "anchorMethod" in plan_row:
            require(row.get("anchorMethod") == plan_row.get("anchorMethod"), f"anchorMethod differs from plan at output frame {output_frame}")
    return probe_frames, width, height


def _frame_number(path: Any, expected: int) -> bool:
    return isinstance(path, str) and path == f"frames/{expected:06d}.png"


def _selected_rows(manifest: dict[str, Any], selected_steps: Iterable[int] | None) -> tuple[list[dict[str, Any]], list[int]]:
    rows = list(manifest["frames"])
    by_step = {row["step"]: row for row in rows}
    selected = list(selected_steps) if selected_steps is not None else [row["step"] for row in rows]
    result = []
    for step in selected:
        result.append(by_step.get(step, {"step": step, "missingRow": True}))
    return result, selected


def _read_row_files(
    probe_dir: Path,
    row: dict[str, Any],
    width: int,
    height: int,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    step = row["step"]
    metadata: dict[str, Any] = {"step": step}
    if row.get("missingRow"):
        return None, {**metadata, "category": "missing-frame", "reason": "selected step has no probe row"}
    full_rel = row.get("file")
    native_rel = row.get("probeNativeFile")
    full_path = probe_dir / full_rel if isinstance(full_rel, str) else None
    native_path = probe_dir / native_rel if isinstance(native_rel, str) else None
    if not full_path or not full_path.is_file() or not native_path or not native_path.is_file():
        return None, {**metadata, "category": "missing-frame", "reason": "full or probe-native PNG is missing"}
    try:
        full_w, full_h, _, full_hash = _png_header(full_path)
        native_w, native_h, _, native_hash = _png_header(native_path)
    except AuditError as exc:
        return None, {**metadata, "category": "missing-frame", "reason": str(exc)}
    if (full_w, full_h) != (width, height) or (native_w, native_h) != (width, height):
        return None, {**metadata, "category": "missing-frame", "reason": "PNG dimensions differ from manifest"}
    if full_hash != row.get("sha256") or native_hash != row.get("nativeCaptureSha256"):
        return None, {**metadata, "category": "missing-frame", "reason": "PNG SHA-256 differs from manifest"}
    try:
        rgba = _rgba(native_path)
    except AuditError as exc:
        return None, {**metadata, "category": "missing-frame", "reason": str(exc)}
    if rgba.shape != (height, width, 4):
        return None, {**metadata, "category": "missing-frame", "reason": "decoded RGBA extent differs from manifest"}
    metadata.update(
        fullFile=full_rel,
        nativeFile=native_rel,
        fullSha256=full_hash,
        nativeSha256=native_hash,
        dimensions=[width, height],
        rgba=True,
    )
    return {"rgba": rgba, "metadata": metadata}, metadata


def _source_bundle(input_dir: Path) -> tuple[dict[str, Any], dict[str, Any], int, dict[str, Any], bytes, Any, Any]:
    try:
        data, proof, total, digests = source(input_dir)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise AuditError(f"invalid verified source bundle: {exc}") from exc
    glb_path = input_dir / "model.glb"
    try:
        glb = glb_path.read_bytes()
        doc, binary = verified_document(glb, proof)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise AuditError(f"verified GLB could not be opened: {exc}") from exc
    return data, proof, total, digests, glb, doc, binary


def _view_runtime(
    name: str,
    input_dir: Path,
    probe_dir: Path,
    plan_path: Path | None = None,
    selected_steps: Iterable[int] | None = None,
) -> dict[str, Any]:
    """Validate a view and retain in-memory evidence for cross-view casts."""
    input_dir = input_dir.resolve()
    probe_dir = probe_dir.resolve()
    plan_path = (plan_path or input_dir / "camera-plan.json").resolve()
    data, proof, total, digests, glb, doc, binary = _source_bundle(input_dir)
    plan = load_json(plan_path)
    try:
        verified_rows = verify_teaching_plan(data, plan, glb, proof)
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise AuditError(f"camera plan failed source-prefix verification: {exc}") from exc
    require(len(verified_rows) == len(plan.get("frames", [])), "camera plan verification row count mismatch")
    manifest = load_json(probe_dir / "frame-manifest.json")
    probe_frames, width, height = validate_manifest_binding(
        manifest, plan, plan_path, data, proof, digests, total
    )
    rows, selected = _selected_rows(manifest, selected_steps)
    require(all(1 <= step <= total for step in selected), "selected source step is outside the verified bundle")
    max_step = max(selected)
    raycast = source_meshes(doc, binary, data["steps"], max_step)
    results = []
    decoded: dict[tuple[int, int], np.ndarray] = {}
    regions: dict[tuple[int, int], list[float]] = {}
    for row in rows:
        step = row["step"]
        decoded_record, metadata = _read_row_files(probe_dir, row, width, height)
        if decoded_record is None:
            result = {**metadata, "selected": True}
            results.append(result)
            continue
        decoded_image = decoded_record["rgba"]
        actual = row.get("actualCamera")
        anchor = row.get("screenAnchor")
        alpha = None
        if finite_vector(anchor, 2) and 0 <= anchor[0] <= 1 and 0 <= anchor[1] <= 1:
            pixel = _anchor_pixel(anchor, width, height)
            x, y = pixel["index"]
            alpha = int(decoded_image[y, x, 3])
        hud = row.get("hud") if isinstance(row.get("hud"), dict) else {}
        popup = hud.get("nativePopupRegion") if isinstance(hud.get("nativePopupRegion"), dict) else {}
        try:
            region = _safe_region(popup.get("region"), width, height)
        except AuditError as exc:
            result = {
                **metadata,
                "selected": True,
                "category": "invalid-camera",
                "reason": str(exc),
                "actualCamera": actual,
                "screenAnchor": anchor,
            }
            results.append(result)
            continue
        result = classify_anchor(step, actual, anchor, alpha, raycast, width, height, region)
        result.update(
            metadata,
            outputFrame=row["outputFrame"],
            selected=True,
            sourceStep=step,
            targetStep=step,
            anchorMethod=row.get("anchorMethod"),
            actualCamera=actual,
            screenAnchor=anchor,
            legacyAnchor=row.get("legacyAnchor"),
            visible=row.get("visible"),
            node=row.get("node"),
        )
        results.append(result)
        key = (row["outputFrame"], step)
        decoded[key] = decoded_image
        regions[key] = region
    counts = {category: 0 for category in CATEGORY_PRIORITY}
    for row in results:
        counts[row["category"]] = counts.get(row["category"], 0) + 1
    passed = bool(results) and all(row["category"] == TRUE_CATEGORY for row in results if row.get("selected"))
    report = {
        "view": name,
        "status": "passed" if passed else "failed",
        "passed": passed,
        "input": str(input_dir),
        "probe": str(probe_dir),
        "cameraPlan": str(plan_path),
        "cameraPlanSha256": sha(plan_path),
        "source": digests,
        "totalSteps": total,
        "range": manifest["range"],
        "probeFrames": probe_frames,
        "dimensions": [width, height],
        "selectedSteps": selected,
        "alphaThreshold": ALPHA_THRESHOLD,
        "summary": {"selected": len(results), **counts},
        "rows": results,
    }
    return {"report": report, "raycast": raycast, "decoded": decoded, "regions": regions}


def audit_view(
    name: str,
    input_dir: Path,
    probe_dir: Path,
    plan_path: Path | None = None,
    selected_steps: Iterable[int] | None = None,
) -> dict[str, Any]:
    return _view_runtime(name, input_dir, probe_dir, plan_path, selected_steps)["report"]


def _camera_distance(left: Any, right: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "eyeDistance": None,
        "targetDistance": None,
        "fovDelta": None,
        "sameCamera": False,
    }
    if not isinstance(left, dict) or not isinstance(right, dict):
        return result
    for key in ("eye", "target"):
        if (
            _camera_problem(left) is None
            and _camera_problem(right) is None
            and finite_vector(left.get(key))
            and finite_vector(right.get(key))
        ):
            result[f"{key}Distance"] = float(np.linalg.norm(np.asarray(left[key]) - np.asarray(right[key])))
    if _camera_problem(left) is None and _camera_problem(right) is None:
        result["fovDelta"] = float(right["fov"]) - float(left["fov"])
    result["sameCamera"] = (
        left.get("projection") == right.get("projection")
        and all(close_vector(left.get(key), right.get(key)) for key in ("eye", "target", "up"))
        and close_number(left.get("fov"), right.get("fov"))
    )
    return result


def _reproject_anchor(
    source_row: dict[str, Any],
    target: dict[str, Any],
    target_row: dict[str, Any],
) -> dict[str, Any]:
    """Read the target PNG and cast a fresh ray for the source view's anchor."""
    anchor = source_row.get("screenAnchor")
    step = target_row["step"]
    output_frame = target_row["outputFrame"]
    key = (output_frame, step)
    target_report = target["report"]
    if key not in target["decoded"] or key not in target["regions"]:
        return {
            "category": "missing-frame",
            "reason": "target view has no decoded probe frame",
            "firstHitStep": None,
            "alpha": None,
            "outputFrame": output_frame,
        }
    width, height = target_report["dimensions"]
    alpha = None
    if not _anchor_problem(anchor):
        x, y = _anchor_pixel(anchor, width, height)["index"]
        alpha = int(target["decoded"][key][y, x, 3])
    target_camera = target_row.get("actualCamera")
    camera_error = _camera_problem(target_camera)
    if camera_error:
        result = {
            "category": "invalid-camera",
            "reason": camera_error,
            "firstHitStep": None,
            "alpha": alpha,
        }
    else:
        result = classify_anchor(
            step,
            target_camera,
            anchor,
            alpha,
            target["raycast"],
            width,
            height,
            target["regions"][key],
        )
    result["outputFrame"] = output_frame
    return result


def cross_view_report(runtimes: list[dict[str, Any]]) -> dict[str, Any]:
    by_view = {
        runtime["report"]["view"]: {
            (row["outputFrame"], row["step"]): row for row in runtime["report"]["rows"]
        }
        for runtime in runtimes
    }
    runtime_by_view = {runtime["report"]["view"]: runtime for runtime in runtimes}
    common = sorted(set.intersection(*(set(rows) for rows in by_view.values()))) if by_view else []
    steps = []
    for output_frame, step in common:
        rows = {name: by_view[name][(output_frame, step)] for name in by_view}
        item = {
            "outputFrame": output_frame,
            "step": step,
            "targetStep": step,
            "views": {},
            "reprojections": {},
        }
        for name, row in rows.items():
            item["views"][name] = {
                "category": row.get("category"),
                "reason": row.get("reason"),
                "firstHitStep": row.get("firstHitStep"),
                "screenAnchor": row.get("screenAnchor"),
                "anchorMethod": row.get("anchorMethod"),
                "alpha": row.get("alpha"),
                "pixel": row.get("pixel"),
                "margins": row.get("margins"),
                "actualCamera": row.get("actualCamera"),
            }
        names = list(rows)
        item["cameraDelta"] = {
            f"{left}->{right}": _camera_distance(
                rows[left].get("actualCamera"), rows[right].get("actualCamera")
            )
            for left in names
            for right in names
            if left != right
        }
        for source in names:
            for target in names:
                if source != target:
                    item["reprojections"][f"{source}->{target}"] = _reproject_anchor(
                        rows[source], runtime_by_view[target], rows[target]
                    )
        steps.append(item)
    statuses = {
        name: {category: sum(row.get("category") == category for row in rows.values()) for category in CATEGORY_PRIORITY}
        for name, rows in by_view.items()
    }
    reprojection_counts = {
        pair: {
            category: sum(
                item["reprojections"][pair]["category"] == category for item in steps
            )
            for category in CATEGORY_PRIORITY
        }
        for pair in steps[0]["reprojections"]
    } if steps else {}
    return {
        "diagnosticOnly": True,
        "publicReleaseEligible": False,
        "nativeProof": False,
        "status": "diagnostic",
        "comparison": "anchors are reprojected into independently measured cameras with original-pixel alpha and fresh exact-prefix rays",
        "alphaThreshold": ALPHA_THRESHOLD,
        "views": list(by_view),
        "commonSteps": common,
        "statusCounts": statuses,
        "reprojectionCounts": reprojection_counts,
        "steps": steps,
    }


def _view_specs(values: list[list[str]] | None, positional: list[str]) -> list[tuple[str, Path, Path, Path | None]]:
    result = []
    for value in values or []:
        require(len(value) in (3, 4), "--view requires NAME INPUT PROBE [CAMERA_PLAN]")
        result.append((value[0], Path(value[1]), Path(value[2]), Path(value[3]) if len(value) == 4 else None))
    if positional:
        require(len(positional) in (2, 3), "positional input requires INPUT PROBE [CAMERA_PLAN]")
        result.append(("view", Path(positional[0]), Path(positional[1]), Path(positional[2]) if len(positional) == 3 else None))
    require(result, "provide --view NAME INPUT PROBE [CAMERA_PLAN] or INPUT PROBE [CAMERA_PLAN]")
    require(len({name for name, *_ in result}) == len(result), "view names must be unique")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", nargs="+", action="append", metavar=("NAME INPUT PROBE [CAMERA_PLAN]"), help="repeat for each view")
    parser.add_argument("--steps", help="comma-separated selected source steps; default is every probe row")
    parser.add_argument("--out", type=Path, help="write the diagnostic report JSON")
    parser.add_argument("--cross-out", type=Path, help="write the multi-view cross report JSON")
    parser.add_argument("paths", nargs="*", help="legacy single view: INPUT PROBE [CAMERA_PLAN]")
    args = parser.parse_args(argv)
    try:
        selected = parse_steps(args.steps)
        specs = _view_specs(args.view, args.paths)
        runtimes = [
            _view_runtime(name, input_dir, probe, plan, selected)
            for name, input_dir, probe, plan in specs
        ]
        views = [runtime["report"] for runtime in runtimes]
        report = {
            "diagnosticOnly": True,
            "publicReleaseEligible": False,
            "nativeProof": False,
            "schema": "n19-anchor-audit-v1",
            "anchorMethodUnderTest": ANCHOR_METHOD,
            "alphaThreshold": ALPHA_THRESHOLD,
            "status": "passed" if all(view["passed"] for view in views) else "failed",
            "summary": {
                "views": {view["view"]: view["summary"] for view in views},
                "everySelectedStepHasTrueAnchor": all(view["passed"] for view in views),
            },
            "views": views,
        }
        cross = cross_view_report(runtimes) if len(runtimes) > 1 else None
        if cross is not None:
            report["crossView"] = cross
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if args.cross_out and cross is not None:
            args.cross_out.parent.mkdir(parents=True, exist_ok=True)
            args.cross_out.write_text(json.dumps(cross, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "passed" else 1
    except AuditError as exc:
        report = {
            "diagnosticOnly": True,
            "publicReleaseEligible": False,
            "nativeProof": False,
            "schema": "n19-anchor-audit-v1",
            "status": "error",
            "error": str(exc),
        }
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
