"""The producer and all native render jobs agree on the exact CJK font bytes."""
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import arachne_visual_fonts as fonts


class VisualFontTest(unittest.TestCase):
    fixture = b"fixture font"
    row = ("frozen-ref", "Sans", "test.otf", "Test Font", sha256(fixture).hexdigest())

    def test_same_source_fallback_and_no_network_for_consumers(self):
        unavailable = HTTPError("raw", 503, "Backend unavailable", {}, None)
        with tempfile.TemporaryDirectory() as tmp, patch.object(fonts, "FONTS", (self.row,)):
            directory = Path(tmp)
            with patch.object(fonts, "_request", side_effect=[unavailable, self.fixture]) as fetch:
                self.assertEqual(fonts.prepare(directory)[0]["sha256"], self.row[-1])
                self.assertEqual(fetch.call_count, 2)
                self.assertIn("/frozen-ref/Sans/", fetch.call_args_list[0].args[0])
                self.assertIn("?ref=frozen-ref", fetch.call_args_list[1].args[0])
            with patch.object(fonts, "_request", side_effect=AssertionError("unexpected network")):
                self.assertEqual(fonts.verify(directory), fonts.prepare(directory))
                (directory / self.row[2]).write_bytes(b"bad")
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    fonts.verify(directory)
            (directory / self.row[2]).unlink()
            with self.assertRaisesRegex(ValueError, "Missing or invalid"):
                fonts.verify(directory)

    def test_hash_mismatch_fails_closed_without_trying_other_transport(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(fonts, "FONTS", (self.row,)):
            with patch.object(fonts, "_request", return_value=b"not pinned") as fetch:
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    fonts.prepare(Path(tmp))
                fetch.assert_called_once()
                self.assertFalse((Path(tmp) / self.row[2]).exists())

    def test_transient_both_transports_then_retry(self):
        unavailable = HTTPError("raw", 503, "Backend unavailable", {}, None)
        with patch.object(fonts, "_request", side_effect=[unavailable, unavailable, self.fixture]) as fetch:
            with patch.object(fonts.time, "sleep") as sleep:
                self.assertEqual(fonts._download(self.row), self.fixture)
                self.assertEqual(fetch.call_count, 3)
                sleep.assert_called_once_with(fonts.BACKOFF[0])

    def test_each_workflow_has_one_producer_and_offline_consumers(self):
        for name in ("arachne-directed-preview.yml", "arachne-full-release.yml"):
            content = (ROOT / ".github/workflows" / name).read_text()
            self.assertEqual(content.count("arachne_visual_fonts.py prepare"), 1)
            self.assertEqual(content.count("name: v8-pinned-fonts"), 3 if name == "arachne-directed-preview.yml" else 2)
            self.assertEqual(content.count("install_arachne_visual_fonts.ps1"), 1)
            self.assertNotIn("raw.githubusercontent.com/notofonts", content)
            self.assertLess(content.index("arachne_visual_fonts.py prepare"), content.index("\n  render:"))
            self.assertGreater(content.index("install_arachne_visual_fonts.ps1"), content.index("\n  render:"))


if __name__ == "__main__":
    unittest.main()
