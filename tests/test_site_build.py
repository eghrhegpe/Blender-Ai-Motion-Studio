# test-suite: audit strict_site script order=2
"""Compatibility entry point for all static-site contracts.

Historically one 1,600-line test module; contracts now live in focused modules:
test_site_home.py, test_site_course.py, test_site_practice.py,
test_site_manifest.py and test_site_visual.py, with shared fixtures in
site_build_support.py. Running this file (or --strict-site in run_tests.py)
still executes every contract.
"""
try:
    from .test_site_home import SiteHomeContractTest
    from .test_site_course import SiteCourseContractTest, LearningFirstCoursePageTest
    from .test_site_practice import SitePracticeContractTest, PracticeCenterContractTest, MirrorBudgetContractTest
    from .test_site_manifest import SiteManifestContractTest, MirrorEntryMergeTest
    from .test_site_visual import (SiteVisualContractTest, PresentationPreviewThemeTest,
                                   SiteDedupContractTest, CoverSourceContractTest)
    from .site_build_support import ROOT, parse, unittest  # re-export legacy names
except ImportError:  # direct execution: python tests/test_site_build.py
    from test_site_home import SiteHomeContractTest
    from test_site_course import SiteCourseContractTest, LearningFirstCoursePageTest
    from test_site_practice import SitePracticeContractTest, PracticeCenterContractTest, MirrorBudgetContractTest
    from test_site_manifest import SiteManifestContractTest, MirrorEntryMergeTest
    from test_site_visual import (SiteVisualContractTest, PresentationPreviewThemeTest,
                                  SiteDedupContractTest, CoverSourceContractTest)
    from site_build_support import ROOT, parse, unittest  # re-export legacy names

if __name__ == "__main__":
    unittest.main()
