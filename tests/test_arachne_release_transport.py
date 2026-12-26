# test-suite: unit
"""Arachne release transport: authenticate metadata only; never assets/redirects."""
from pathlib import Path
from contextlib import redirect_stdout
import io
import tempfile
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import arachne_release_index as index


TAG = "arachne-full-v8-n19-landscape-" + "a" * 40
METADATA = f"https://api.github.com/repos/{index.REPO}/releases/tags/{TAG}"
MEDIA = f"{index.GITHUB}/releases/download/{TAG}/n19-full-landscape.mp4"
SECRET = "synthetic-test-token-not-valid"


class ReleaseTransportTests(unittest.TestCase):
    def request(self, url, token=SECRET):
        response = Mock()
        response.geturl.return_value = url
        opener = Mock()
        opener.open.return_value = response
        with patch.dict(index.os.environ, {"GITHUB_TOKEN": token}, clear=True), patch.object(index, "build_opener", return_value=opener):
            self.assertIs(index.open_public(url), response)
        request = opener.open.call_args.args[0]
        self.assertEqual(opener.open.call_args.kwargs, {"timeout": 60})
        return request

    def test_token_is_sent_only_on_repository_release_metadata(self):
        request = self.request(METADATA)
        self.assertEqual(request.get_header("Authorization"), f"Bearer {SECRET}")
        self.assertNotIn("Authorization", request.headers)
        self.assertEqual(request.unredirected_hdrs["Authorization"], f"Bearer {SECRET}")
        self.assertFalse(self.request(METADATA, "").has_header("Authorization"))
        for url in (
            MEDIA,
            MEDIA.replace("n19-full-landscape.mp4", "frame-manifest.json"),
            MEDIA.replace("n19-full-landscape.mp4", "steps.json"),
            f"https://api.github.com/repos/{index.REPO}/releases/assets/123",
            "https://api.github.com/repos/other/other/releases/tags/same",
            METADATA + "?other=1",
            "https://release-assets.githubusercontent.com/tokenized/asset?sig=presigned-fake",
            "https://objects.githubusercontent.com/public",
        ):
            with self.subTest(url=url):
                self.assertFalse(self.request(url).has_header("Authorization"))

    def test_reject_untrusted_initial_url_before_network_or_token(self):
        for url in ("https://api.github.com.evil.example/path", "http://api.github.com/path",
                    "https://public@api.github.com/path", "https://api.github.com:8443/path"):
            with self.subTest(url=url), patch.object(index, "build_opener") as open_mock:
                with self.assertRaisesRegex(ValueError, "invalid public release URL"):
                    index.open_public(url)
                open_mock.assert_not_called()

    def test_redirects_strip_credentials_even_for_same_host(self):
        for req in (self.request(METADATA),
                    Request(METADATA, headers={"Authorization": "Bearer " + SECRET})):
            for target in (MEDIA, "https://release-assets.githubusercontent.com/signed/path",
                           "https://objects.githubusercontent.com/public", METADATA):
                with self.subTest(target=target):
                    redirect = index.Redirects().redirect_request(req, None, 302, "Found", {}, target)
                    self.assertEqual(redirect.full_url, target)
                    self.assertFalse(redirect.has_header("Authorization"))
            for target in ("https://example.invalid/signed", "http://api.github.com/path",
                           "https://api.github.com.evil.example/path"):
                with self.subTest(target=target), self.assertRaisesRegex(ValueError, "outside public GitHub hosts"):
                    index.Redirects().redirect_request(req, None, 302, "Found", {}, target)

    def test_metadata_failure_removes_old_public_receipt_and_never_fetches_media(self):
        root = Path(__file__).resolve().parents[1]
        row = {"scene": "n19", "format": "landscape", "tag": TAG}
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            folder = cache / TAG
            folder.mkdir()
            receipt = folder / "arachne-public-release.json"
            receipt.write_text('{"public":true}')
            error = HTTPError(METADATA + "?sensitive=" + SECRET, 429, "rate limited", {}, io.BytesIO(SECRET.encode()))
            output = io.StringIO()
            with patch.object(index, "read_index", return_value=[row]), \
                 patch.object(index, "open_public", side_effect=error) as fetch, redirect_stdout(output):
                index.stage(root, cache)
            fetch.assert_called_once_with(METADATA)
            self.assertFalse(receipt.exists())
            self.assertIn("release not verified; hidden (HTTPError 429)", output.getvalue())
            self.assertNotIn(SECRET, output.getvalue())

    def test_http_diagnostic_discloses_status_not_url_or_body(self):
        error = HTTPError("https://release-assets.githubusercontent.com/path?sig=" + SECRET,
                          403, "forbidden", {}, io.BytesIO(SECRET.encode()))
        self.assertEqual(index.error_kind(error), "HTTPError 403")
        self.assertNotIn(SECRET, index.error_kind(error))


if __name__ == "__main__":
    unittest.main()
