"""Explicit course-owned Blender gates. Discover metadata, never import test code."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess

MANIFEST = "course-gate.json"
_COURSE = re.compile(r"[a-z0-9][a-z0-9_-]*")
_TEST = re.compile(r"test_[a-z0-9_]+\.py")
_DOMAIN = re.compile(r"course-[a-z0-9][a-z0-9_-]*")
_COHORTS = frozenset({"course-bow"})
_DEPS = frozenset({"render-runtime", "straight-clearance"}) | _COHORTS
PHASES = ("before-native-replay", "after-native-replay")
_FIELDS = {"test", "domain", "order", "scope", "depends_on"}


@dataclass(frozen=True)
class CourseGate:
    label: str
    script: str
    domain: str
    order: int
    patterns: tuple
    depends_on: tuple
    phase: str = PHASES[0]


def _regular(path):
    return not path.is_symlink() and path.is_file()


def _unique_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key: {key}")
        out[key] = value
    return out


def discover_course_gates(root, existing_labels=(), existing_domains=()):
    """Only explicit manifests in real course source directories participate."""
    root = Path(root)
    courses, tests = root / "courses", root / "tests"
    if courses.is_symlink():
        raise ValueError("courses must be a real directory")
    if not courses.is_dir():
        return ()
    labels, domains, result = set(existing_labels), set(existing_domains), []
    for folder in sorted(courses.iterdir()):
        manifest = folder / MANIFEST
        if not manifest.exists() and not manifest.is_symlink():
            continue
        if (folder.is_symlink() or not _COURSE.fullmatch(folder.name)
                or not _regular(manifest) or not _regular(folder / f"{folder.name}.json")):
            raise ValueError(f"{manifest}: expected a real course source and manifest")
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
        except (OSError, ValueError) as exc:
            raise ValueError(f"{manifest}: invalid manifest: {exc}") from exc
        if not isinstance(data, dict) or set(data) != {"gates"} or not isinstance(data["gates"], list) or not data["gates"]:
            raise ValueError(f"{manifest}: expected a nonempty gates array")
        for row in data["gates"]:
            if (not isinstance(row, dict) or not _FIELDS <= set(row)
                    or set(row)-_FIELDS-{"phase"}):
                raise ValueError(f"{manifest}: expected fields {sorted(_FIELDS)}")
            label, domain, order = row["test"], row["domain"], row["order"]
            scope, dependencies = row["scope"], row["depends_on"]
            phase = row.get("phase", PHASES[0])
            if phase not in PHASES:
                raise ValueError(f"{manifest}: invalid phase")
            if (not isinstance(label, str) or not _TEST.fullmatch(label) or tests.is_symlink()
                    or not _regular(tests / label) or label in labels):
                raise ValueError(f"{manifest}: missing, invalid, or duplicate test basename")
            if not isinstance(domain, str) or not _DOMAIN.fullmatch(domain) or domain in domains:
                raise ValueError(f"{manifest}: missing, invalid, or duplicate course domain")
            if type(order) is not int or not 0 <= order <= 10000 or scope not in ("course", "variants"):
                raise ValueError(f"{manifest}: invalid order or scope")
            if (not isinstance(dependencies, list)
                    or any(not isinstance(tag, str) or tag not in _DEPS for tag in dependencies)
                    or len(set(dependencies)) != len(dependencies)):
                raise ValueError(f"{manifest}: invalid or duplicate shared dependency")
            script = "tests/" + label
            prefix = f"courses/{folder.name}"
            patterns = [f"{prefix}/{MANIFEST}", script]
            if scope == "variants":
                patterns += [f"{prefix}/variants/**", f"{prefix}/{folder.name}.json"]
            else:
                patterns.append(f"{prefix}/**")
            labels.add(label)
            domains.add(domain)
            result.append(CourseGate(label, script, domain, order, tuple(patterns), tuple(dependencies), phase))
    return tuple(sorted(result, key=lambda gate: (gate.order, gate.domain)))

def is_manifest_path(path):
    parts = path.split("/")
    return len(parts) == 3 and parts[0] == "courses" and parts[2] == MANIFEST


def retired_course_gates(root, base, changed_paths, current_gates):
    """Find previously declared labels lost from the candidate; no checkout/import."""
    before = set()
    for path in sorted(set(changed_paths)):
        if not is_manifest_path(path):
            continue
        listing = subprocess.run(["git", "ls-tree", "-z", base, "--", path], cwd=root,
                                 capture_output=True, check=True)
        if not listing.stdout:
            continue  # new manifest
        old = subprocess.run(["git", "show", f"{base}:{path}"], cwd=root,
                             capture_output=True, check=True)
        data = json.loads(old.stdout.decode("utf-8"), object_pairs_hook=_unique_object)
        if not isinstance(data, dict) or not isinstance(data.get("gates"), list):
            raise ValueError(f"{base}:{path}: cannot read prior gate inventory")
        for row in data["gates"]:
            if not isinstance(row, dict) or not isinstance(row.get("test"), str) or not _TEST.fullmatch(row["test"]):
                raise ValueError(f"{base}:{path}: invalid prior gate label")
            before.add(row["test"])
    return sorted(before-{gate.label for gate in current_gates})
