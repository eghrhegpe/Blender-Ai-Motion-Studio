"""How wide an inset may be before it crosses the face it is cutting into.

For a regular n-gon the inradius is R*cos(pi/n), so a border wider than that has
nowhere to go: every edge is pushed past the centre and the new ring folds outward.
The published quarry film insets a 5 cm tapered top by an absolute 0.16 m, which
is why its tower grows a flare instead of a rim.

Expressing the border as a fraction of the inradius makes the rule portable: the
same proportion holds on a cup rim, a boot sole or a machine housing. 0.32 is the
ratio the 1 m billet already uses (0.16 m of a 0.5 m inradius), so the fixed rule
reproduces the billet numbers exactly and only changes parts that were wrong.
"""

INSET_OF_INRADIUS = 0.32
SINK_PER_INSET = 0.3125          # the recorder's 0.05 m sink on a 0.16 m inset


def face_inradius(radius, segments, taper=1.0, bevel=0.0):
    """Inradius of a regular face left after tapering and bevelling a cylinder."""
    top = radius * taper
    return top * __import__("math").cos(__import__("math").pi / segments) - bevel


def tower_inset(radius, segments, taper, bevel):
    """Border width and how far the inset face sinks, both derived from the face."""
    width = INSET_OF_INRADIUS * face_inradius(radius, segments, taper, bevel)
    return width, SINK_PER_INSET * width