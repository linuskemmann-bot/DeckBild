import tempfile,unittest
from unittest.mock import patch
from direct_updater.github_releases import GitHub,GitHubError,compatible_releases
from direct_updater.github_web import PublicGitHub
from direct_updater.state import State

REPO="linuskemmann-bot/DeckBild"
LAB="linuskemmann-bot/DeckBild-Lab"
def latest(repo=REPO,tag="v0.3.76"):
    name=repo.split("/")[1]+"-"+tag[1:]+".zip"
    root="https://github.com/"+repo
    return {"draft":False,"prerelease":False,"tag_name":tag,"html_url":root+"/releases/tag/"+tag,
        "assets":[{"name":name,"browser_download_url":root+"/releases/download/"+tag+"/"+name,
                   "digest":"sha256:"+"a"*64,"size":14419275,"state":"uploaded"}]}
class LatestTests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.github=GitHub(State(d.name))
    def test_latest_precedes_stale_cached_list(self):
        with patch.object(self.github,"get",return_value=latest()) as get,patch.object(PublicGitHub,"releases",return_value=[{"tag_name":"v0.3.73"}]):
            releases=self.github.releases(REPO.lower(),True)
        self.assertEqual(releases[0]["tag_name"],"v0.3.76")
        self.assertEqual(compatible_releases({"name":"DeckBild","package_name":"deckbild"},releases)[0][0][2]["name"],"DeckBild-0.3.76.zip")
        get.assert_called_once_with("/repos/"+REPO+"/releases/latest",refresh=True,ttl=60)
    def test_first_page_and_revalidation(self):
        for refresh in (False,True):
            with patch.object(self.github,"get",return_value=latest()),patch.object(PublicGitHub,"release_page",return_value={"releases":[{"id":"v0.3.73","tag_name":"v0.3.73"}],"next":"page:2"}):
                p=self.github.release_page(REPO,refresh=refresh)
                self.assertEqual([x["id"] for x in p["releases"]],["v0.3.76","v0.3.73"])
                self.assertEqual(p["next"],"page:2")
    def test_html_failure_and_lab(self):
        with patch.object(self.github,"get",return_value=latest(LAB,"v0.4.29")),patch.object(PublicGitHub,"releases",side_effect=GitHubError("stale")):
            self.assertEqual(self.github.releases(LAB)[0]["tag_name"],"v0.4.29")
    def test_no_rest_on_unrelated_repositories_or_later_pages(self):
        with patch.object(self.github,"get",side_effect=AssertionError("unexpected REST")) as get,patch.object(PublicGitHub,"releases",return_value=[]),patch.object(PublicGitHub,"release_page",return_value={"releases":[],"next":None}):
            self.assertEqual(self.github.releases("owner/plugin"),[])
            self.github.release_page(REPO,"page:2")
            get.assert_not_called()
    def test_deduplicate_and_rate_fallback(self):
        with patch.object(self.github,"get",return_value=latest()),patch.object(PublicGitHub,"releases",return_value=[{"tag_name":"v0.3.76"}]):
            self.assertEqual(len(self.github.releases(REPO)),1)
        with patch.object(self.github,"get",side_effect=GitHubError("rate limit")),patch.object(PublicGitHub,"releases",return_value=[{"tag_name":"v0.3.73"}]):
            self.assertEqual(self.github.releases(REPO)[0]["tag_name"],"v0.3.73")
    def test_reject_unsafe_metadata(self):
        for mut in (
            lambda r:r.update(draft=True),
            lambda r:r.update(prerelease=True),
            lambda r:r.update(html_url="https://evil.example/"),
            lambda r:r["assets"][0].update(browser_download_url="https://evil.example/"),
            lambda r:r["assets"][0].update(digest="sha256:abc"),
            lambda r:r["assets"][0].update(state="new"),
            lambda r:r["assets"][0].update(size=True),
            lambda r:r["assets"].append(r["assets"][0].copy())):
            r=latest();mut(r)
            with patch.object(self.github,"get",return_value=r):
                self.assertIsNone(self.github._deckbild_latest(REPO))
if __name__=="__main__":unittest.main()
