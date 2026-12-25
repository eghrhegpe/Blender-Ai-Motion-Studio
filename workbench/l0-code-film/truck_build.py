"""Pickup build. One part group per function; these lines are what the film shows.

MB is injected by the renderer (see pilot_build.py). Nothing here knows about
cameras, frames or materials: an op only creates geometry.
"""

import sys

OPS = []
MB = None
CURRENT = 0


def op(label):
    """Record the source line of the decorated call, so the code panel can follow it."""

    def wrap(fn):
        OPS.append({"line": sys._getframe(1).f_lineno, "label": label, "fn": fn, "objects": []})
        return fn

    return wrap


@op("chassis")
def chassis():
    MB.box("chassis", (8.2, 2.6, 0.35), (0, 0, 0.55))


@op("wheels")
def wheels():
    for x in (-2.7, 2.4):
        for y in (-1.25, 1.25):
            MB.cylinder(f"wheel_{x}_{y}", 0.62, 0.42, (x, y, 0.62), segments=24, axis="y")


@op("axles")
def axles():
    for x in (-2.7, 2.4):
        MB.cylinder(f"axle_{x}", 0.11, 2.5, (x, 0, 0.62), segments=12, axis="y")


@op("cab")
def cab():
    MB.box("cab", (2.5, 2.4, 1.5), (2.55, 0, 1.45))


@op("cab roof")
def cab_roof():
    MB.box("cab_roof", (2.55, 2.45, 0.16), (2.55, 0, 2.28))


@op("windshield")
def windshield():
    MB.box("windshield", (0.08, 2.0, 0.72), (3.78, 0, 1.95))


@op("bed floor")
def bed_floor():
    MB.box("bed_floor", (5.0, 2.5, 0.18), (-1.55, 0, 0.82))


@op("bed ribs")
def bed_ribs():
    for i in range(6):
        MB.box(f"rib_{i}", (0.09, 2.42, 0.94), (-3.4 + i * 0.72, 0, 1.32))


@op("bed walls")
def bed_walls():
    MB.box("bed_left", (5.0, 0.14, 1.0), (-1.55, 1.2, 1.32))
    MB.box("bed_right", (5.0, 0.14, 1.0), (-1.55, -1.2, 1.32))
    MB.box("bed_back", (0.14, 2.5, 1.0), (-4.0, 0, 1.32))


@op("headboard")
def headboard():
    MB.box("headboard", (0.16, 2.5, 1.35), (1.06, 0, 1.5))


@op("bumper")
def bumper():
    MB.box("bumper", (0.3, 2.55, 0.28), (3.95, 0, 0.72))


@op("headlights")
def headlights():
    for y in (-0.95, 0.95):
        MB.box(f"lamp_{y}", (0.12, 0.34, 0.22), (3.9, y, 1.12))


@op("mirrors")
def mirrors():
    for y in (-1.35, 1.35):
        MB.box(f"mirror_{y}", (0.1, 0.1, 0.28), (3.65, y, 1.98))


@op("exhaust")
def exhaust():
    MB.cylinder("stack", 0.09, 1.1, (1.15, 1.02, 2.35), segments=12)


@op("fuel tank")
def tank():
    MB.cylinder("tank", 0.34, 1.1, (0.1, -1.32, 0.82), segments=20, axis="x")


def build(mb):
    """Run every op once, in recorded order, tagging whoever creates geometry now."""
    global MB, CURRENT
    MB = mb
    for index, item in enumerate(OPS):
        CURRENT = index
        item["fn"]()