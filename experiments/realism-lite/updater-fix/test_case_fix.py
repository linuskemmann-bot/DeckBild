"""Run in the patched upstream checkout against synthetic and live public metadata."""
import unittest,tempfile
from direct_updater.github_web import ReleasePage,AssetPage,PublicGitHub,_repo_prefix_match
from direct_updater.state import State
class CaseTests(unittest.TestCase):
    def test_release_case(self):
        for repo in ('linuskemmann-bot/DeckBild','linuskemmann-bot/deckbild','LINUSKEMMANN-BOT/DECKBILD'):
            p=ReleasePage(repo)
            p.feed('<input id="release-filter" value="prerelease:false draft:false"><section data-release-anchor="release-v0.3.57"><include-fragment src="https://github.com/linuskemmann-bot/DeckBild/releases/expanded_assets/v0.3.57"></include-fragment></section>')
            self.assertEqual(p.versions(),['v0.3.57'])
    def test_exact_tag_and_host(self):
        prefix='https://github.com/Owner/Repo/releases/expanded_assets/vABC'
        for other in ['https://github.com/owner/repo/releases/expanded_assets/vabc','https://evil.example/owner/repo/releases/expanded_assets/vABC','https://github.com/owner/repo2/releases/expanded_assets/vABC','https://github.com/owner/repo/Releases/expanded_assets/vABC']:
            self.assertFalse(_repo_prefix_match(other,prefix))
    def test_asset_case(self):
        p=AssetPage('linuskemmann-bot/deckbild','v0.3.57')
        p.feed('<ul><li><a href="/linuskemmann-bot/DeckBild/releases/download/v0.3.57/DeckBild-0.3.57.zip">ZIP</a></li></ul>')
        self.assertEqual(p.assets[0]['name'],'DeckBild-0.3.57.zip')
    def test_live(self):
        with tempfile.TemporaryDirectory() as d:
            gh=PublicGitHub(State(d))
            for repo in ('linuskemmann-bot/DeckBild','linuskemmann-bot/deckbild'):
                self.assertEqual(gh.manifest(repo,'plugin.json')['name'],'DeckBild')
                url='https://github.com/'+repo+'/releases?q=prerelease%3Afalse%20draft%3Afalse'
                p=ReleasePage(repo);p.feed(gh.text(url,True));self.assertIn('v0.3.57',p.versions())
                a=AssetPage(repo,'v0.3.57');a.feed(gh.text('https://github.com/'+repo+'/releases/expanded_assets/v0.3.57',True));self.assertIn('DeckBild-0.3.57.zip',[x['name'] for x in a.assets])
                print('LIVE_OK',repo,p.versions()[:3],flush=True)
if __name__=='__main__':unittest.main()
