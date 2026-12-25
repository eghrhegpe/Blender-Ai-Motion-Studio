"""Render an L0 build documentary: real code line + incremental geometry + live counts.

Run: blender -b --factory-startup --python pilot_build.py
Outputs raw frames and stats.json; compose.py adds the code panel afterwards.
"""

import bpy
import bmesh
import hashlib
import json
import math
import os
import shutil
import sys
import time

from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import truck_build  # noqa: E402
import l0_incremental  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "frames_raw")
MANIFEST = os.path.join(ROOT, "render_manifest.json")
TRACK = os.path.join(ROOT, "camera_track.json")
os.makedirs(RAW, exist_ok=True)

FPS = 30
SECONDS = 8
PER_OP = 15
CENTER = Vector((0.0, 0.0, 1.2))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 640
scene.render.resolution_y = 360
scene.render.image_settings.file_format = "PNG"
scene.render.film_transparent = False

shading = scene.display.shading
shading.light = "STUDIO"
shading.color_type = "MATERIAL"
shading.show_shadows = True
shading.show_cavity = True
shading.cavity_type = "BOTH"
shading.background_type = "VIEWPORT"
shading.background_color = (0.043, 0.047, 0.058)


def material(name, rgb):
    made = bpy.data.materials.new(name)
    made.diffuse_color = (*rgb, 1.0)
    return made


GRAY = material("gray", (0.40, 0.42, 0.45))
HOT = material("hot", (1.00, 0.72, 0.10))

PALETTE = {
    "rubber": material("rubber", (0.095, 0.098, 0.105)),
    "steel": material("steel", (0.46, 0.48, 0.51)),
    "steel_dark": material("steel_dark", (0.34, 0.36, 0.39)),
    "glass": material("glass", (0.22, 0.30, 0.36)),
    "lamp": material("lamp", (0.88, 0.82, 0.62)),
    "chrome": material("chrome", (0.62, 0.64, 0.67)),
    "copper": material("copper", (0.60, 0.34, 0.16)),
}


def palette_for(name):
    if name.startswith(("wheel", "axle")):
        return PALETTE["rubber"]
    if name.startswith(("rib", "bed", "headboard")):
        return PALETTE["steel_dark"]
    if name.startswith("windshield"):
        return PALETTE["glass"]
    if name.startswith(("lamp", "mirror")):
        return PALETTE["lamp"] if name.startswith("lamp") else PALETTE["chrome"]
    if name.startswith("bumper"):
        return PALETTE["chrome"]
    if name.startswith("tank"):
        return PALETTE["copper"]
    if name.startswith("stack"):
        return PALETTE["chrome"]
    return PALETTE["steel"]


class Builder:
    """Minimal mb.* surface: each call creates one object tagged with the current op."""

    def _finish(self, name, bm, location, rotation):
        # Line of the mb.* call that produced this object, not the decorator.
        line = sys._getframe(2).f_lineno
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        obj.location = location
        obj.rotation_euler = rotation
        bpy.context.collection.objects.link(obj)
        mesh.materials.append(palette_for(name))
        obj["base_material"] = palette_for(name)
        index = truck_build.CURRENT
        obj["step"] = index
        obj["line"] = line
        truck_build.OPS[index]["objects"].append(obj)
        truck_build.OPS[index].setdefault("lines", []).append(line)
        return obj

    def box(self, name, size, location, rotation=(0.0, 0.0, 0.0)):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
        return self._finish(name, bm, Vector(location), rotation)

    def cylinder(self, name, radius, depth, location, segments=16, axis="z"):
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=True, cap_tris=True, segments=segments, radius1=radius, radius2=radius, depth=depth
        )
        rotation = (0.0, 0.0, 0.0)
        if axis == "x":
            rotation = (0.0, math.radians(90), 0.0)
        elif axis == "y":
            rotation = (math.radians(90), 0.0, 0.0)
        return self._finish(name, bm, Vector(location), rotation)


def triangle_count(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def look_at(camera, target):
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


truck_build.build(Builder())
OPS = truck_build.OPS
print(f"ops={len(OPS)} objects={sum(len(o['objects']) for o in OPS)}")

def step_bounds(item):
    corners = []
    for obj in item["objects"]:
        for corner in obj.bound_box:
            corners.append(obj.matrix_world @ Vector(corner))
    low = Vector((min(c[i] for c in corners) for i in range(3)))
    high = Vector((max(c[i] for c in corners) for i in range(3)))
    return low, high



total_tris = sum(triangle_count(obj) for item in OPS for obj in item["objects"])
total_parts = sum(len(item["objects"]) for item in OPS)

events = []
for op_index, item in enumerate(OPS):
    total_in_op = len(item["objects"])
    for k, obj in enumerate(item["objects"]):
        label = item["label"] if total_in_op == 1 else f'{item["label"]} · {k + 1}/{total_in_op}'
        events.append({"obj": obj, "line": obj.get("line", item["line"]), "label": label, "op": op_index})

cumulative = []
running_low = running_high = None
running_tris = 0
for event in events:
    obj = event["obj"]
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    low = Vector((min(c[i] for c in corners) for i in range(3)))
    high = Vector((max(c[i] for c in corners) for i in range(3)))
    running_low = low if running_low is None else Vector((min(running_low[i], low[i]) for i in range(3)))
    running_high = high if running_high is None else Vector((max(running_high[i], high[i]) for i in range(3)))
    running_tris += triangle_count(obj)
    event["tris"] = running_tris
    cumulative.append(
        {
            "low": list(running_low),
            "high": list(running_high),
            "center": list((running_low + running_high) / 2),
            "radius": (running_high - running_low).length / 2,
        }
    )

FLOOR = max((Vector(cumulative[-1]["high"]) - Vector(cumulative[-1]["low"])).length / 2 * 1.35, 7.0)
total_events = len(events)
total_parts = total_events
total_tris = running_tris

camera_data = bpy.data.cameras.new("cam")
camera_data.lens = 52
camera = bpy.data.objects.new("cam", camera_data)
bpy.context.collection.objects.link(camera)
scene.camera = camera

PER_EVENT = 12
frames = PER_EVENT * total_events


def smoothstep(edge0, edge1, x):
    t = min(max((x - edge0) / (edge1 - edge0), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


# ---- Plan every frame before rendering: this is pure math, no GL, milliseconds. ----
CONFIG = dict(engine="BLENDER_WORKBENCH", res=[640, 360], perEvent=PER_EVENT, lens=52,
              elevation=0.52, orbit=[-42, 10], floor="max(diag*1.35, 7.0)", wide_factor=3.0,
              wide_cap=26.0, close_min=3.4, close_factor=8.0, close_span=0.6,
              close_ratio=0.22, pixel_threshold=115.0, sensor=36.0,
              hot=[round(c, 4) for c in HOT.diffuse_color[:3]],
              palette={k: [round(c, 4) for c in v.diffuse_color[:3]] for k, v in PALETTE.items()},
              fps=FPS)
ENGINE_SIG = hashlib.sha256(json.dumps(CONFIG, sort_keys=True).encode()).hexdigest()


def frame_plan(frame, cam_pos, last_step=-1):
    """Camera and visibility for one frame.

    Two order dependencies are load-bearing, both inherited from the single-loop version:
    the probe ray starts from the previous frame's camera, and it runs against the previous
    frame's visibility. Re-adding frames 12-23 as close-ups without the second one puts a
    ray through the not-yet-built cargo bed and kills the wheel close-up."""
    step = min(frame // PER_EVENT, total_events - 1)
    local = frame - step * PER_EVENT
    u = local / (PER_EVENT - 1)

    view = cumulative[step]
    frame_radius = view["radius"]
    wide_target = Vector(view["center"]).lerp(Vector(cumulative[step]["center"]), 0.18)
    wide_dist = float(min(max(frame_radius * 3.0, FLOOR), 26.0))

    obj_corners = [events[step]["obj"].matrix_world @ Vector(c) for c in events[step]["obj"].bound_box]
    part_center = sum(obj_corners, Vector()) / len(obj_corners)
    part_extent = max((Vector(c) - part_center).length for c in obj_corners)

    close_dist = float(min(max(part_extent * 8.0, 3.4), wide_dist * 0.6))
    close_target = part_center
    projected_px = 640.0 * (2.0 * part_extent) / (2.0 * close_dist * (18.0 / 52.0))
    close = part_extent < 0.22 * frame_radius and projected_px >= 115.0
    if close:
        for index, event in enumerate(events):
            event["obj"].hide_render = index > last_step
        bpy.context.view_layer.update()
        probe = close_target + (cam_pos - close_target).normalized() * close_dist
        direction = (close_target - probe).normalized()
        hit, _, _, _, hit_obj, _ = scene.ray_cast(
            bpy.context.view_layer.depsgraph, probe, direction, distance=close_dist
        )
        visible_objects = {event["obj"] for event in events[: step + 1]}
        if hit and hit_obj is not None and hit_obj not in visible_objects:
            close = False
    if not close:
        close_dist, close_target = wide_dist, wide_target

    weight = smoothstep(0.0, 0.35, u) * (1.0 - smoothstep(0.62, 1.0, u))
    target = wide_target.lerp(close_target, weight)
    distance = wide_dist + (close_dist - wide_dist) * weight

    angle = math.radians(-42 + 10 * math.sin(math.pi * frame / max(frames - 1, 1)))
    elevation = 0.52
    location = Vector((
        target.x + distance * math.cos(angle) * math.cos(elevation),
        target.y + distance * math.sin(angle) * math.cos(elevation),
        target.z + distance * math.sin(elevation),
    ))
    return dict(frame=frame, step=step, close=close, weight=weight, target=target,
                distance=distance, location=location)


plans = []
cam_pos = Vector((0.0, 0.0, 0.0))
last_step = -1
for frame in range(frames):
    plan = frame_plan(frame, cam_pos, last_step)
    cam_pos = plan["location"]
    last_step = plan["step"]
    plans.append(plan)

with open(TRACK, "w") as handle:
    json.dump({"fps": FPS, "frames": frames, "perEvent": PER_EVENT,
               "engine": ENGINE_SIG,
               "camera": {"lens": 52, "sensor": 36, "elevation": 0.52},
               "track": [{"frame": p["frame"], "step": p["step"],
                          "mode": "close" if p["close"] else "wide",
                          "push": round(p["weight"], 4),
                          "target": [round(v, 6) for v in p["target"]],
                          "distance": round(p["distance"], 6),
                          "location": [round(v, 6) for v in p["location"]]} for p in plans]},
              handle, ensure_ascii=False, indent=1)


def geometry_signature(obj):
    """What the part actually is: world-space vertices, triangles, material colours.

    The bounding box is not a proxy for geometry. A wheel can be rebuilt inside the same box
    with the same triangle count and still look different, and every later frame would then
    reuse a picture of the old wheel.
    """
    mesh = obj.data
    matrix = obj.matrix_world
    verts = [[round(value, 6) for value in (matrix @ vertex.co)] for vertex in mesh.vertices]
    tris = [list(polygon.vertices) for polygon in mesh.polygons]
    slots = []
    for slot in obj.material_slots:
        material = slot.material
        colour = material.diffuse_color[:3] if material else None
        slots.append([round(value, 4) for value in colour] if colour else None)
    return l0_incremental.digest_bytes(json.dumps([verts, tris, slots]).encode())


PERTURB = os.environ.get("L0_PERTURB", "").strip()
if PERTURB:
    # Negative control: rebuild one part inside its own bounding box. Same box, same triangle
    # count, same camera - only the mesh differs. If the cache keys the box instead of the
    # geometry, every later segment keeps a picture of the old part.
    target = events[int(PERTURB)]["obj"]
    mesh = target.data
    box_before = [list(v) for v in target.bound_box]
    tris_before = len(mesh.polygons)
    extremes = []
    for axis in range(3):
        values = [vertex.co[axis] for vertex in mesh.vertices]
        extremes.append((min(values), max(values)))
    moved = 0
    for index, vertex in enumerate(mesh.vertices):
        if index % 2:
            continue
        co = vertex.co.copy()
        for axis in range(3):
            low, high = extremes[axis]
            if abs(co[axis] - low) < 1e-9 or abs(co[axis] - high) < 1e-9:
                continue
            co[axis] += 0.001
        if co != vertex.co:
            vertex.co = co
            moved += 1
    mesh.update()
    bpy.context.view_layer.update()
    box_after = [list(v) for v in target.bound_box]
    print(f"perturb {PERTURB}: moved={moved} tris={tris_before}->{len(mesh.polygons)} "
          f"box_same={box_before == box_after}")

scene_signatures = l0_incremental.scene_signatures(
    [geometry_signature(event["obj"]) for event in events])
for event, signature in zip(events, scene_signatures):
    event["scene"] = signature


def part_signature(event):
    """What a segment actually depends on: the part's footprint, not the source file."""
    corners = [event["obj"].matrix_world @ Vector(c) for c in event["obj"].bound_box]
    return dict(label=event["label"], line=event["line"], tris=event["tris"],
                low=[round(min(c[i] for c in corners), 6) for i in range(3)],
                high=[round(max(c[i] for c in corners), 6) for i in range(3)])


def segment_key(step, segment):
    """One key per event. The camera slice is in here on purpose: the framing is cumulative,
    so a part edited late changes nothing before it and everything after."""
    return l0_incremental.segment_key(
        ENGINE_SIG, part_signature(events[step]), step + 1,
        [dict(frame=p["frame"], close=p["close"], weight=round(p["weight"], 6),
              target=[round(v, 6) for v in p["target"]],
              distance=round(p["distance"], 6),
              location=[round(v, 6) for v in p["location"]]) for p in segment],
        scene=events[step]["scene"])


digest_file = l0_incremental.digest_file


# Every segment keeps the frames it rendered under its own key, so going back to an
# earlier version of a part is a hit too instead of a second render. `seen` accumulates
# every key this project has ever produced, not just the latest run.
previous = {}
seen = {}
if os.path.isfile(MANIFEST):
    try:
        with open(MANIFEST) as handle:
            old = json.load(handle)
        if old.get("signature") == ENGINE_SIG:
            previous = {item["step"]: item for item in old.get("segments", [])}
            seen = {item["key"]: item for item in old.get("seen", [])}
    except (ValueError, KeyError):
        previous = {}
for item in previous.values():
    seen.setdefault(item["key"], item)


def segment_dir(key):
    return l0_incremental.segment_folder(RAW, key)


def segment_is_reusable(step, key):
    """Reuse only when this exact key was rendered before and its frames are intact.

    Old manifests wrote frames straight into RAW; adopt those once by linking them under the
    key, so the first run after this change costs nothing.
    """
    item = seen.get(key)
    folder = segment_dir(key)
    wanted = [frame_item["file"] for frame_item in (item or {}).get("frames", [])]
    if item and wanted and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
        for name in wanted:
            source = os.path.join(RAW, name)
            if not os.path.isfile(source):
                return None
            target = os.path.join(folder, name)
            if not os.path.isfile(target):
                try:
                    os.link(source, target)
                except OSError:
                    shutil.copy2(source, target)
    return l0_incremental.plan_reuse(item, key, folder)


def publish(key, files):
    """Point RAW/NNNN.png at the winning version. Hard links, so both versions survive."""
    folder = segment_dir(key)
    for frame_item in files:
        target = os.path.join(RAW, frame_item["file"])
        if os.path.exists(target):
            os.remove(target)
        try:
            os.link(os.path.join(folder, frame_item["file"]), target)
        except OSError:
            shutil.copy2(os.path.join(folder, frame_item["file"]), target)


stats = []
segments = []
started = time.time()
rendered_frames = reused_frames = 0
LIMIT = int(os.environ.get("L0_LIMIT", "0").strip() or 0) or total_events
LIMIT = min(LIMIT, total_events)
# A limited run renders into the same cache but leaves the manifest alone: it is there to
# observe which segments hit, not to publish a film that stops halfway.
partial = LIMIT < total_events
for step in range(LIMIT):
    segment = plans[step * PER_EVENT:(step + 1) * PER_EVENT]
    key = segment_key(step, segment)
    reused = segment_is_reusable(step, key)
    if partial:
        print(f"step={step} label={events[step]['label']} key={key[:12]} "
              f"{'hit' if reused else 'MISS'}", flush=True)
    files = []
    if reused:
        files = reused
        reused_frames += len(segment)
        for plan in segment:
            stats.append(dict(frame=plan["frame"], step=plan["step"],
                              line=events[plan["step"]]["line"],
                              label=events[plan["step"]]["label"],
                              parts=plan["step"] + 1,
                              triangles=events[plan["step"]]["tris"],
                              totalParts=total_parts, totalTriangles=total_tris,
                              camera={"mode": "close" if plan["close"] else "wide",
                                      "push": round(plan["weight"], 3),
                                      "target": list(plan["target"]),
                                      "distance": plan["distance"]}))
        publish(key, files)
        seen[key] = dict(step=step, key=key, frames=files)
        segments.append(dict(step=step, start=segment[0]["frame"], stop=segment[-1]["frame"] + 1,
                             key=key, frames=files))
        continue

    for plan in segment:
        step_index = plan["step"]
        for index, event in enumerate(events):
            event["obj"].hide_render = index > step_index
            event["obj"].material_slots[0].material = (
                HOT if index == step_index else event["obj"].get("base_material", GRAY))
        camera.location = plan["location"]
        look_at(camera, plan["target"])
        stats.append(dict(frame=plan["frame"], step=step_index,
                          line=events[step_index]["line"], label=events[step_index]["label"],
                          parts=step_index + 1, triangles=events[step_index]["tris"],
                          totalParts=total_parts, totalTriangles=total_tris,
                          camera={"mode": "close" if plan["close"] else "wide",
                                  "push": round(plan["weight"], 3),
                                  "target": list(plan["target"]),
                                  "distance": plan["distance"]}))
        name = "%04d.png" % plan["frame"]
        folder = segment_dir(key)
        if not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        files.append(dict(file=name, sha256=digest_file(path)))
        rendered_frames += 1
    publish(key, files)
    seen[key] = dict(step=step, key=key, frames=files)
    segments.append(dict(step=step, start=segment[0]["frame"], stop=segment[-1]["frame"] + 1,
                         key=key, frames=files))

if partial:
    print(f"partial run: {rendered_frames} rendered, {reused_frames} reused")
    raise SystemExit(0)

with open(MANIFEST, "w") as handle:
    json.dump({"schema": 1, "signature": ENGINE_SIG, "config": CONFIG,
               "frames": frames, "perEvent": PER_EVENT, "events": total_events,
               "segments": segments,
               "seen": sorted(seen.values(), key=lambda item: (item["step"], item["key"]))},
              handle, ensure_ascii=False, indent=1)

with open(os.path.join(ROOT, "stats.json"), "w") as handle:
    json.dump(
        {
            "fps": FPS,
            "frames": frames,
            "framePerEvent": PER_EVENT,
            "events": [
                {"index": i, "line": e["line"], "label": e["label"], "op": e["op"],
                 "triangles": e["tris"], "frameBounds": cumulative[i]}
                for i, e in enumerate(events)
            ],
            "totalParts": total_parts,
            "totalTriangles": total_tris,
            "render": {"renderedFrames": rendered_frames, "reusedFrames": reused_frames,
                       "segments": total_events,
                       "reusedSegments": sum(1 for s in segments if s["frames"]
                                             and previous.get(s["step"], {}).get("key") == s["key"])},
            "perFrame": stats,
        },
        handle,
        ensure_ascii=False,
        indent=1,
    )
print(f"events={total_events} per_event={PER_EVENT} frames={frames} "
      f"rendered={rendered_frames} reused={reused_frames} in {time.time()-started:.1f}s")
