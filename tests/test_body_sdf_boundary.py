"""The heavy research suite must not leak into the lightweight test runner."""
import unittest
import run_tests


class BodySdfBoundaryTest(unittest.TestCase):
    def test_dedicated_sdf_suite_does_not_enter_runtime_gates(self):
        self.assertIn("test_body_sdf", run_tests.SUITES["manual"])
        self.assertNotIn("test_body_sdf", run_tests.SUITES["unit"])
        self.assertNotIn("test_body_sdf.py", run_tests.OPT_IN_SUITES)
        self.assertNotIn("tests.test_body_sdf", run_tests.GATES[0][1])
        workflow = run_tests.ROOT / ".github/workflows/body-sdf.yml"
        source = workflow.read_text(encoding="utf-8")
        self.assertIn("python -m unittest tests.test_body_sdf -v", source)
        self.assertIn("tools/body_sdf/**", source)
        self.assertIn("workflow_dispatch", source)
