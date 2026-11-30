"""Regression test of the actual staging gate, not only GitHub HTML parsing."""
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from direct_updater import package_validation as pv
from direct_updater.github_web import AssetPage, ReleasePage

CANON = "linuskemmann-bot/DeckBild"
URL = "https://github.com/" + CANON + "/releases/download/v0.3.62/DeckBild-0.3.62.zip"

class GateReached(Exception):
    pass

class Tests(unittest.TestCase):
    def stage(self, repo, url):
        with tempfile.TemporaryDirectory() as d:
            return pv.stage_download({"browser_download_url": url}, repo, "DeckBild", "0.3.62", d)
    def test_actual_staging_gate_all_casings(self):
        for repo in [CANON, CANON.lower(), CANON.upper()]:
            with self.subTest(repo=repo), patch.object(pv, "check_download_url", side_effect=GateReached) as security:
                with self.assertRaises(GateReached):
                    self.stage(repo, URL)
                security.assert_called_once_with(URL)
    def test_unrelated_or_malformed_urls_rejected_before_io(self):
        for url in [
            URL.replace("linuskemmann-bot", "other-owner"),
            URL.replace("/DeckBild/", "/DeckBild-Lab/"),
            URL.replace("github.com", "github.com.evil.example"),
            URL.replace("github.com", "user@github.com"),
            URL.replace("/releases/", "/Releases/"),
            URL + "?x=1", URL + "#fragment",
            URL.replace("v0.3.62", ".."),
            URL.replace("v0.3.62", "%2e%2e"),
            URL.replace("DeckBild-0.3.62.zip", "foo%2fbar.zip"),
            URL.replace("DeckBild-0.3.62.zip", "foo%5cbar.zip"),
        ]:
            with self.subTest(url=url), patch.object(pv, "check_download_url") as security:
                with self.assertRaisesRegex(ValueError, "Asset does not belong"):
                    self.stage(CANON.lower(), url)
                security.assert_not_called()
    def test_insecure_scheme_still_rejected(self):
        with self.assertRaises(ValueError):
            self.stage(CANON.lower(), URL.replace("https:", "http:"))
    def test_previous_metadata_fix_remains(self):
        for repo in (CANON, CANON.lower(), CANON.upper()):
            p = ReleasePage(repo)
            p.feed('<input id="release-filter" value="prerelease:false draft:false"><section data-release-anchor="release-v0.3.62"><include-fragment src="https://github.com/'+CANON+'/releases/expanded_assets/v0.3.62"></include-fragment></section>')
            self.assertIn("v0.3.62", p.versions())
            a = AssetPage(repo, "v0.3.62")
            a.feed('<ul><li><a href="/'+CANON+'/releases/download/v0.3.62/DeckBild-0.3.62.zip">ZIP</a></li></ul>')
            self.assertEqual(a.assets[0]["browser_download_url"], URL)
    @unittest.skipUnless(os.environ.get("DDU_LIVE_ASSET"), "live asset not supplied")
    def test_real_deckbild_asset_stages_with_lowercase_repo(self):
        asset = json.loads(os.environ["DDU_LIVE_ASSET"])
        with tempfile.TemporaryDirectory() as d:
            result = pv.stage_download(asset, CANON.lower(), "DeckBild", "0.3.62", d,
                                       expected_root="DeckBild", expected_package_name="deckbild")
            self.assertEqual(result["version"], "0.3.62")
            self.assertEqual(result["root"], "DeckBild")
            self.assertTrue(pathlib.Path(result["artifact"].removeprefix("file://")).is_file())

if __name__ == "__main__":
    unittest.main(verbosity=2)
