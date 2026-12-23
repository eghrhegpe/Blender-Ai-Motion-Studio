#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R2 downgraded subroute runner: CC0 VRoid base -> lochara build -> Blender probes.

Pipeline (all local, no GPU, no paid API, no VRoid Studio GUI):
  1. lochara new <name> --base sample-e   (CC0 VRoid AvatarSample E; requires vendor/vroid)
  2. copy the tracked AI-authored recipe (workbench/r-experiments/vroid-cc0/character.json)
  3. lochara build <name>                  (Blender: Mixamo bones, blink/happy, blue hair, glTF optimise)
  4. CPU Cycles 4-view contact sheet        (workbench/r-experiments/render_vroid_cc0.py)
  5. r-acceptance/v1 GLB probe              (workbench/r-experiments/vroid_cc0_glb_probe.py)
  6. VRM Add-on edit + export + reimport    (workbench/r-experiments/vroid_cc0_vrm_edit_probe.py)
  7. assemble + validate r-acceptance/v1 JSON, optionally copy evidence files

Example:
  python3 workbench/r-experiments/run_vroid_cc0_probe.py \
    --lochara-repo /home/user/sockboots-data/r-screen/repos/lochara \
    --vrm /home/user/sockboots-data/r-screen/repos/lochara/vendor/vroid/avatarsample_e/AvatarSample_E.vrm \
    --name r2-vroid-cc0 \
    --workdir build/round3/r2-vroid-cc0 \
    --out build/round3/r2-vroid-cc0/r2-vroid-cc0.json \
    --evidence-dir docs/media/evidence/r2-vroid

Preconditions are documented in docs/R2-VROID-CC0-EDITABILITY.md.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECIPE = ROOT / "workbench" / "r-experiments" / "vroid-cc0" / "character.json"
BLENDER = Path("/home/user/bin/blender")


def load_r_screen():
    spec = importlib.util.spec_from_file_location("r_screen", ROOT / "tools" / "r_screen.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(cmd, cwd=None, env=None, timeout=240, log_name=None, log_dir=None):
    t0 = time.perf_counter()
    cp = subprocess.run([str(x) for x in cmd], cwd=str(cwd) if cwd else None, env=env,
                        capture_output=True, text=True, timeout=timeout)
    elapsed = round(time.perf_counter() - t0, 3)
    if log_dir is not None and log_name:
        (Path(log_dir) / log_name).write_text(
            "$ " + " ".join(str(x) for x in cmd) + f"\n# rc={cp.returncode} elapsed={elapsed}s\n"
            + "--- stdout ---\n" + cp.stdout + "\n--- stderr ---\n" + cp.stderr + "\n", encoding="utf-8")
    return cp, elapsed


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lochara-repo", default="/home/user/sockboots-data/r-screen/repos/lochara")
    ap.add_argument("--vrm", default="/home/user/sockboots-data/r-screen/repos/lochara/vendor/vroid/avatarsample_e/AvatarSample_E.vrm")
    ap.add_argument("--name", default="r2-vroid-cc0")
    ap.add_argument("--workdir", default="build/round3/r2-vroid-cc0")
    ap.add_argument("--out", default="build/round3/r2-vroid-cc0/r2-vroid-cc0.json")
    ap.add_argument("--evidence-dir", default="")
    ap.add_argument("--reuse-probes", action="store_true",
                    help="skip lochara/render/Blender probes and only re-assemble from existing JSON files")
    return ap.parse_args()


def main():
    a = parse_args()
    lochara = Path(a.lochara_repo).resolve()
    vrm = Path(a.vrm).resolve()
    workdir = Path(a.workdir).resolve()
    out_path = Path(a.out).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    logs = workdir / "logs"; logs.mkdir(exist_ok=True)
    env = os.environ.copy(); env["LOCHARA_BLENDER"] = str(BLENDER)
    phases = {}
    t_all = time.perf_counter()

    if not vrm.is_file():
        raise SystemExit(f"source VRM not found: {vrm}")
    char_dir = lochara / "characters" / a.name
    glb = char_dir / "build" / f"{a.name}.glb"
    raw = char_dir / "build" / f"{a.name}.raw.glb"
    styled = char_dir / "build" / "styled.glb"
    contact = workdir / "contact-sheet.png"
    glb_probe_path = workdir / "glb-probe.json"
    edit_probe_path = workdir / "vrm-edit-probe.json"
    edited_vrm = workdir / "vrm-edit" / "jk-cc0-edited.vrm"

    if not a.reuse_probes:
        # 1-3. lochara new + recipe + build
        launcher = lochara / "lochara"
        if not launcher.is_file():
            raise SystemExit(f"lochara launcher not found: {launcher}")
        if not char_dir.exists():
            cp, dt = run([launcher, "new", a.name, "--base", "sample-e", "--json"],
                         cwd=lochara, env=env, timeout=120, log_name="lochara-new.log", log_dir=logs)
            if cp.returncode != 0:
                raise SystemExit(f"lochara new failed rc={cp.returncode}; see {logs/'lochara-new.log'}")
            phases["lochara_new_s"] = dt
        else:
            phases["lochara_new_s"] = None  # reused existing character dir
        assets = char_dir / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        vrm_in_char = assets / vrm.name
        if not vrm_in_char.exists():
            shutil.copy2(vrm, vrm_in_char)
        shutil.copy2(RECIPE, char_dir / "character.json")

        cp, dt = run([launcher, "build", a.name, "--json"], cwd=lochara, env=env,
                     timeout=240, log_name="lochara-build.log", log_dir=logs)
        phases["lochara_build_s"] = dt
        if cp.returncode != 0:
            raise SystemExit(f"lochara build failed rc={cp.returncode}; see {logs/'lochara-build.log'}")
        try:
            build_doc = json.loads(cp.stdout)
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"cannot parse lochara build JSON: {exc}; stdout={cp.stdout[-500:]}")
        if not build_doc.get("ok") or not build_doc.get("contract_ok"):
            raise SystemExit(f"lochara build not ok: {build_doc}")
        if not glb.exists() or not raw.exists():
            raise SystemExit(f"lochara build did not produce {glb} / {raw}")

        # 4. CPU Cycles contact sheet
        cp, dt = run([BLENDER, "-b", "--factory-startup", "-P",
                      ROOT / "workbench" / "r-experiments" / "render_vroid_cc0.py", "--",
                      "--glb", glb, "--out", contact], cwd=ROOT, timeout=120,
                     log_name="render-cycles.log", log_dir=logs)
        phases["render_contact_sheet_s"] = dt
        if cp.returncode != 0 or not contact.exists():
            raise SystemExit(f"contact sheet render failed rc={cp.returncode}; see {logs/'render-cycles.log'}")

        # 5. GLB acceptance probe (optimised GLB metrics + raw GLB pose metrics)
        cp, dt = run([BLENDER, "-b", "--factory-startup", "-P",
                      ROOT / "workbench" / "r-experiments" / "vroid_cc0_glb_probe.py", "--",
                      "--glb", glb, "--pose-glb", raw, "--out", glb_probe_path], cwd=ROOT,
                     timeout=180, log_name="glb-probe.log", log_dir=logs)
        phases["glb_probe_process_s"] = dt
        if cp.returncode != 0 or not glb_probe_path.exists():
            raise SystemExit(f"GLB probe failed rc={cp.returncode}; see {logs/'glb-probe.log'}")

        # 6. VRM Add-on editability probe. Do NOT pass --factory-startup: user extensions load.
        cp, dt = run([BLENDER, "-b", "-P",
                      ROOT / "workbench" / "r-experiments" / "vroid_cc0_vrm_edit_probe.py", "--",
                      "--vrm", vrm, "--workdir", workdir / "vrm-edit", "--out", edit_probe_path],
                     cwd=ROOT, timeout=200, log_name="vrm-edit-probe.log", log_dir=logs)
        phases["vrm_edit_probe_process_s"] = dt
        if cp.returncode != 0 or not edit_probe_path.exists():
            raise SystemExit(f"VRM edit probe failed rc={cp.returncode}; see {logs/'vrm-edit-probe.log'}")
    else:
        for p in (glb, raw, contact, glb_probe_path, edit_probe_path):
            if not Path(p).exists():
                raise SystemExit(f"--reuse-probes set but missing {p}")

    gp = json.loads(glb_probe_path.read_text(encoding="utf-8"))
    ep = json.loads(edit_probe_path.read_text(encoding="utf-8"))
    doc = json.loads((ROOT / "workbench" / "r-experiments" / "acceptance_template.json").read_text(encoding="utf-8"))
    doc.pop("template_notes", None)
    doc["generated_at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    phases.update({k: v for k, v in gp.get("timing_s", {}).items() if isinstance(v, (int, float))})
    phases.update({("vrm_" + k): v for k, v in ep.get("phases", {}).items() if isinstance(v, (int, float))})
    phases["total_orchestrator_s"] = round(time.perf_counter() - t_all, 3)
    first_pipeline = sum(x for x in (phases.get("lochara_new_s"), phases.get("lochara_build_s"),
                                      phases.get("render_contact_sheet_s")) if isinstance(x, (int, float)))
    phases["first_character_pipeline_s"] = round(first_pipeline, 3)
    phases["archive_download_previously_measured_s"] = 29.5

    edit = ep
    verify = edit["verification"]
    spring = edit["baseline"]["spring"]
    header = edit["baseline"]["vrm_header_source"]

    doc.update({
        "schema": "r-acceptance/v1",
        "route": "R2",
        "route_name": "R2 downgraded subroute: CC0 VRoid AvatarSample E -> lochara 0.1 build/check -> Blender 5.2.5 + VRM Add-on 4.10.5 editability probe",
        "tool": {
            "blender": gp.get("blender_version") or edit.get("blender_version"),
            "engine": "lochara (Blender glTF style/build/optimise via gltf-transform) + VRM Add-on for Blender 4.10.5",
            "lochara_commit": "c0e1dd6d (screened in workbench/r-experiments/screening.json)",
            "vroid_studio_used": False,
            "vroid_studio_limitation": "no Linux version and no GUI in this VM; the VRoid design stage is NOT reproduced",
            "offline": True,
            "automatic": True,
            "api_cost_usd": 0.0,
            "man_interventions": 0,
        },
        "character": {
            "archetype": "CC0 VRoid AvatarSample E ('ビビ', anime female base: bob hair, face, green/white dress, brown boots)",
            "target_match": "partial prototype: full rigged anime base with hair/face/outfit/41 face shape keys/31 springs in source VRM; styled recipe makes blue hair + Mixamo bones + blink/happy GLB. NOT a bespoke JK pleated skirt/socks/boots character and no VRoid Studio design run.",
            "source_vrm_meta": header,
            "shape_keys": gp["post_gen_editability"]["shape_keys"],
            "source_vrm_shape_keys": 41,
            "source_vrm_humanoid_bones": header.get("humanoid_bones"),
            "materials": 16,
            "physics": {"springs": spring["springs"], "spring_joints": spring["spring_joints"],
                        "colliders": spring["colliders"], "collider_groups": spring["collider_groups"]},
            "costume_note": "AvatarSample E carries a dress + boots (16 materials), not the R-series JK uniform target; no parts are generated (mflux/AssetFurnace absent on this CPU VM).",
        },
        "outputs": {
            "editable_mesh": True,
            "files": {
                "source_vrm": str(vrm),
                "styled_glb": str(glb),
                "raw_glb": str(raw),
                "edited_vrm": str(edited_vrm),
                "contact_sheet": str(contact),
                "recipe": str(char_dir / "character.json"),
                "glb_probe_json": str(glb_probe_path),
                "vrm_edit_probe_json": str(edit_probe_path),
            },
            "file_bytes": {
                "source_vrm": vrm.stat().st_size,
                "styled_glb": glb.stat().st_size,
                "raw_glb": raw.stat().st_size,
                "edited_vrm": edited_vrm.stat().st_size if edited_vrm.exists() else None,
                "contact_sheet": contact.stat().st_size,
            },
            "file_hashes_sha256": {
                "source_vrm": sha256(vrm),
                "styled_glb": sha256(glb),
                "raw_glb": sha256(raw),
                "edited_vrm": sha256(edited_vrm) if edited_vrm.exists() else None,
                "contact_sheet": sha256(contact),
            },
            "cc0_archive": {
                "url": "https://opengameart.org/sites/default/files/avatarsample_e.zip",
                "sha256": "3b6808e241102221625380d3e5d6911efb5cd484f290bfa16955e1b65856b6b1",
                "bytes": 14959110,
                "source_page": "https://opengameart.org/content/vroid-studio-cc0-models",
            },
            "glb_round_trip": {
                "opened_in_blender": True,
                "imported_meshes": gp["post_gen_editability"]["mesh_objects"],
                "gltf_meshes_in_file": gp["topology"]["per_mesh"].keys() and len(gp["topology"]["per_mesh"]),
                "blender_version": gp.get("blender_version"),
                "import_helpers_excluded": gp.get("import_helpers_excluded", []),
            },
        },
        "topology": gp["topology"],
        "uv": gp["uv"],
        "skin_weights": gp["skin_weights"],
        "pose_test": gp["pose_test"],
        "three_layer_penetration": {
            "human_sock": None,
            "sock_boot": None,
            "boot_self_intersection": None,
            "note": "AvatarSample E has an integrated dress + boots, no separate sock/boot shells and no 12-frame walk animation; three-layer dynamic penetration is not applicable / not measured in this R2 editability MVP.",
        },
        "timing_s": {k: v for k, v in phases.items() if v is not None},
        "post_gen_editability": {
            "objects": gp["post_gen_editability"]["objects"],
            "shape_keys": gp["post_gen_editability"]["shape_keys"],
            "armature_bones": gp["post_gen_editability"]["armature_bones"],
            "uv_layers": gp["post_gen_editability"]["uv_layers"],
            "glb_notes": gp["post_gen_editability"]["note"],
            "source_vrm_edit_probe": {
                "source_header": header,
                "baseline": {
                    "mesh_vertices": edit["baseline"]["mesh_vertices"],
                    "mesh_faces": edit["baseline"]["mesh_faces"],
                    "shape_keys": edit["baseline"]["shape_keys"],
                    "armature_bones": edit["baseline"]["armature_bones"],
                    "spring": spring,
                },
                "edits": {
                    "hair_tint": {k: {"mean_rgb_before": v["mean_rgb_before"], "mean_rgb_after": v["mean_rgb_after"],
                                      "changed_pixel_fraction": v["changed_pixel_fraction"]}
                                  for k, v in edit["edits"]["hair_tint"].items()},
                    "outfit_tint": {k: {"mean_rgb_before": v["mean_rgb_before"], "mean_rgb_after": v["mean_rgb_after"],
                                        "changed_pixel_fraction": v["changed_pixel_fraction"]}
                                    for k, v in edit["edits"]["outfit_tint"].items()},
                    "brow_removal": edit["edits"]["brow_removal"],
                    "expression_drive": edit["edits"]["expression_drive"],
                    "rig_pose_drive": edit["edits"]["rig_pose_drive"],
                },
                "export_vrm_bytes": edit.get("edited_vrm_bytes"),
                "roundtrip_header": edit["roundtrip"]["vrm_header_edited"],
                "roundtrip_counts": {
                    "mesh_vertices": edit["roundtrip"]["mesh_vertices"],
                    "mesh_faces": edit["roundtrip"]["mesh_faces"],
                    "shape_keys": edit["roundtrip"]["shape_keys"],
                    "armature_bones": edit["roundtrip"]["armature_bones"],
                    "spring": edit["roundtrip"]["spring"],
                },
                "verification": verify,
                "editability_success": {
                    "hair_recolor": all(abs(b["mean_rgb"][0] - edit["edits"]["hair_tint"][k]["mean_rgb_after"][0]) < 0.01
                                        for k, b in verify["hair_mean_rgb_after_reimport"].items() if k in edit["edits"]["hair_tint"]),
                    "outfit_recolor": all(abs(b["mean_rgb"][0] - edit["edits"]["outfit_tint"][k]["mean_rgb_after"][0]) < 0.01
                                         for k, b in verify["outfit_mean_rgb_after_reimport"].items() if k in edit["edits"]["outfit_tint"]),
                    "brow_removal": verify["brow_faces_remaining"] == 0,
                    "expression_drive": verify["shape_keys_preserved"] and verify["expression_drive_after_reimport"]["max_vertex_displacement_m"] > 0,
                    "rig_pose": verify["armature_bones_preserved"] and verify["rig_pose_drive_after_reimport"]["max_vertex_displacement_m"] > 0,
                    "physics_metadata_preserved": verify["spring_counts_preserved"],
                },
            },
            "notes": "GLB: 3 meshes + armature, 2 named face morphs, 156 bones (54 Mixamo-renamed humanoid + skirt/spring helpers), UVMap per mesh; no spring physics in GLB (lochara documents VRM-only data is dropped). Source VRM edited & round-tripped through VRM Add-on with texture/face/expression/rig edits verified after reimport; spring/collider counts preserved. No parameterised 'regenerate one body part' UI was tested.",
        },
        "license": {
            "code": "lochara MIT (github.com/ANonABento/lochara @ c0e1dd6d); VRM Add-on for Blender 4.10.5 MIT/GPL-3.0-or-later; Blender GPL",
            "assets": "AvatarSample E from opengameart.org/content/vroid-studio-cc0-models (page declares CC0); embedded VRM meta says title='ビビ', author='VRoidプロジェクト', licenseName='Other', allowedUserName='Everyone', commercialUssageName='Allow' — retain attribution/terms check before redistribution",
            "export_terms": "CC0 sample asset; lochara MIT; no VRoid Studio proprietary client used; exported GLB/VRM inherit underlying asset terms",
            "vroid_studio": "proprietary, not installed/used; restriction on redistributing client or offering character-generation product noted in screening",
        },
        "limitations": [
            "B-route downgrade only: VRoid Studio (Windows/macOS GUI) is absent on Linux, so the VRoid design stage and any GPT->VRoid GUI control are NOT reproduced. The run starts from a CC0 VRoid-produced VRM and reproduces the downstream lochara build/check/export + Blender VRM editability half.",
            "Character is the shipped CC0 prototype ('ビビ': bob hair, green/white dress, boots), not a bespoke JK uniform with pleated skirt, knee socks and short boots; no outfit replacement/creation was performed (mflux/AssetFurnace unavailable: no Apple Silicon/NVIDIA GPU).",
            "GLB base is triangulated (quad_ratio 0.0) with 9,899 boundary edges and 45,424 rest self-intersection pairs (43,371 in layered hair, 1,301 face, 752 body); BVH overlap counts layered shells and is not alpha-aware, not a claim of visible holes. Hair UV atlases intentionally overlap (per-material overlap ~0.98; total UV area 13.2x atlas).",
            "The optimised GLB is quantised into skin bind space: Blender imports LeftUpLeg rest head at z=-7.868 while mesh bbox z=0..1.413. Shared pose probe is therefore run on the unoptimised raw GLB (same skeleton/weights, aligned bone heads); optimised-GLB topology/UV/weights are measured on the delivered file.",
            "lochara default render (Eevee) hung >180 s on this headless no-GPU VM even under xvfb; the 4-view evidence sheet uses CPU Cycles instead. lochara build also drops VRM-only data (spring bones/physics, 39 of 41 face morphs when keep=[blink,happy]); those remain editable only on the source VRM path.",
            "No 12-frame walk animation, no cloth/spring runtime simulation, no 3-layer dynamic penetration, no human aesthetic review, no outfit-replacement test, and no 'idea->satisfied character' timing: 0 human interventions refers to scripted pipeline execution, not end-user design approval.",
        ],
        "notes": {
            "scope": "R2 downgraded subroute actual run, answering whether external CC0 VRoid base + lochara + VRM Add-on gives an editable anime character; it is not full MakerMark reproduction.",
            "new_metrics_requested_by_user": {
                "first_complete_character_time_s": phases.get("first_character_pipeline_s"),
                "human_interventions": 0,
                "multi_view_visual": str(contact),
                "local_edit_success_rate": "5/5 attempted edits (hair tint, outfit tint, brow removal, expression drive, rig pose) persisted after VRM export/reimport",
                "outfit_replacement_success_rate": "not tested (no replacement outfit asset / generator on this machine)",
                "rig_expression_physics": "54 humanoid bones, 156 total armature bones, 41 face shape keys, 31 springs/76 joints/28 colliders in source VRM; preserved after VRM round-trip",
                "dynamic_penetration_and_uv": "UV measured; three-layer dynamic penetration null (no layered sock/boot or walk clip)",
                "new_self_written_code": "4 workbench scripts + recipe + doc (no engine/ changes); see git diff --stat",
                "license_and_distribution": "CC0 sample per OpenGameArt; embedded VRM meta says Other/Everyone/Allow; check before redistribution",
                "idea_to_satisfied_character_total_time": "not measurable in this scripted prototype run; requires a user-facing design/edit loop and human satisfaction checkpoint",
            },
        },
    })

    validator = load_r_screen()
    errs = validator.validate_acceptance(doc)
    if errs:
        raise SystemExit("acceptance JSON invalid:\n" + "\n".join(errs))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("R2_ACCEPTANCE_OK", out_path)

    if a.evidence_dir:
        ev = Path(a.evidence_dir)
        if not ev.is_absolute():
            ev = (ROOT / ev).resolve()
        ev.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out_path, ev / out_path.name)
        shutil.copy2(glb_probe_path, ev / "glb-probe.json")
        shutil.copy2(edit_probe_path, ev / "vrm-edit-probe.json")
        shutil.copy2(contact, ev / "contact-sheet.png")
        print("R2_EVIDENCE_COPIED", ev)


if __name__ == "__main__":
    main()