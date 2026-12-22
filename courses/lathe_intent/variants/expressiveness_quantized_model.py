"""Pure quantisation helpers for Round-12 production-faithful offline search.

No bpy import here: tests can import this module without Blender.  The
rounding order mirrors courses/goblet/variants/plan_vessel.py exactly:
base ring radius uses 0.01 m rounding, each subsequent ring uses a 0.001
scale factor derived from the previous *declared* ring radius.
"""


def realized_radii(base_cm, factors_milli):
    r = base_cm / 100.0
    out = [r]
    for f in factors_milli:
        r = r * (f / 1000.0)
        out.append(r)
    return out


def declared_from_vars(base_cm, factors_milli):
    """Declared ring radii (4 decimals) that reproduce the quantised factors."""
    d = [round(base_cm / 100.0, 4)]
    for f in factors_milli:
        d.append(round(d[-1] * (f / 1000.0), 4))
    return d


def planner_realized_from_declared(decl):
    """Exact copy of plan_vessel.py's base/factor rounding semantics."""
    d = [round(float(v), 4) for v in decl]
    out = [round(float(f"{d[0]:.2f}"), 2)]
    for i in range(1, len(d)):
        factor = round(d[i] / d[i - 1], 3)
        out.append(out[-1] * float(f"{factor:.3f}"))
    return out


def start_factors(decl):
    """Convert declared ring radii to discrete (base_cm, factors_milli)."""
    d = [round(float(v), 4) for v in decl]
    base_cm = int(round(round(float(f"{d[0]:.2f}"), 2) * 100))
    fac = [int(round(round(d[i] / d[i - 1], 3) * 1000)) for i in range(1, len(d))]
    return base_cm, fac