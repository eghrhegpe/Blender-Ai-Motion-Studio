"""Course-specific legacy domains (evaluated after shared domains)."""

DOMAIN_RULES = (
    ('course-goblet', (
        'courses/goblet/**',
        'courses/goblet_cavity/**',
        'tests/test_goblet_*.py',
    ), (
        'test_docs.py',
        'unit tests',
        'test_goblet_intent.py',
        'test_goblet_mutations.py',
        'test_goblet_variants.py',
        'test_goblet_parametric.py',
        'test_goblet_intent_plan.py',
        'test_lathe_generalization.py',
    )),
    ('course-lathe-intent', (
        'courses/lathe_intent/**',
        'tests/test_lathe_generalization.py',
        'tests/test_feedback_stability.py',
        'tests/test_feedback_trust.py',
        'tests/test_expressiveness_audit.py',
    ), (
        'test_docs.py',
        'test_lathe_generalization.py',
        'test_feedback_stability.py',
        'test_feedback_trust.py',
        'test_expressiveness_audit.py',
    )),
    ('course-bow', (
        'courses/bow/**',
    ), (
        'test_docs.py',
        'unit tests',
    )),
    ('straight-clearance', (
        'engine/geometry_clearance.py',
    ), (
        'unit tests',
    )),
    ('course-generic', (
        'courses/**',
    ), (
        'test_docs.py',
        'unit tests',
        'test_course.py',
    )),
)
