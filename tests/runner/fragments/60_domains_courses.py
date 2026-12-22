"""Course/feature change-domain rules (auto-discovered; order ascending)."""

DOMAIN_RULES = (
    (100, 'course-goblet', ('courses/goblet/**', 'courses/goblet_cavity/**', 'tests/test_goblet_*.py'), ('test_docs.py', 'unit tests', 'test_goblet_intent.py', 'test_goblet_mutations.py', 'test_goblet_variants.py', 'test_goblet_parametric.py', 'test_goblet_intent_plan.py', 'test_lathe_generalization.py')),
    (110, 'course-lathe-intent', ('courses/lathe_intent/**', 'tests/test_lathe_generalization.py', 'tests/test_feedback_stability.py', 'tests/test_feedback_trust.py', 'tests/test_expressiveness_audit.py'), ('test_docs.py', 'test_lathe_generalization.py', 'test_feedback_stability.py', 'test_feedback_trust.py', 'test_expressiveness_audit.py')),
    (120, 'course-bow', ('courses/bow/**',), ('test_docs.py', 'unit tests')),
    # geometry-fast (order 50) already owns tests/test_geometry_*.py; a second
    # exact entry here would be unreachable and is rejected by the registry.
    (130, 'straight-clearance', ('engine/geometry_clearance.py',), ('unit tests',)),
    (140, 'course-generic', ('courses/**',), ('test_docs.py', 'unit tests', 'test_course.py')),
)
