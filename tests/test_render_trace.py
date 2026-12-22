# test-suite: unit order=63
"""Trace host diagnostics must not invent a metric missing in either sample."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'perf'))
from bench_render_trace import host_stats, stats_delta

class TraceStatsTest(unittest.TestCase):
    def test_delta_ignores_missing_counters(self):
        self.assertEqual(stats_delta(dict(process_cpu_s=1.0,major_faults=5),dict(process_cpu_s=2.5,minor_faults=4)),{'process_cpu_s':1.5})
    def test_process_cpu_is_available_and_non_decreasing(self):
        before=host_stats()
        sum(k*k for k in range(10000))
        after=host_stats()
        self.assertGreaterEqual(stats_delta(before,after)['process_cpu_s'],0)

if __name__=='__main__':unittest.main()
