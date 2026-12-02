"""Scoped latest-release fallback for the user's two DeckBild repositories.
Keep upstream HTML discovery, compatibility gates and staging/security review.
Only these two repositories get the extra bounded REST request.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/'direct_updater/github_releases.py'
s=p.read_text()
def replace(a,b):
    global s
    if s.count(a)!=1:raise RuntimeError('unexpected upstream anchor '+a)
    s=s.replace(a,b)
replace('    def releases(self, repo, refresh=False, plugins=None):\n        from .github_web import PublicGitHub\n\n        return PublicGitHub(self.state).releases(repo, refresh, plugins)', '''    def _deckbild_latest(self, repo, refresh=False):
        canonical = {
            "linuskemmann-bot/deckbild": "linuskemmann-bot/DeckBild",
            "linuskemmann-bot/deckbild-lab": "linuskemmann-bot/DeckBild-Lab",
        }.get(repo.lower())
        if canonical is None:
            return None
        try:
            r = self.get("/repos/" + canonical + "/releases/latest",
                         refresh=refresh, ttl=60)
            if not isinstance(r, dict) or r.get("draft") is not False or r.get("prerelease") is not False:
                return None
            tag = r.get("tag_name")
            if not isinstance(tag, str) or not re.fullmatch(r"v[0-9]+\\.[0-9]+\\.[0-9]+", tag):
                return None
            if Version(tag).pre:
                return None
            root = "https://github.com/" + canonical
            if r.get("html_url") != root + "/releases/tag/" + tag:
                return None
            expected = canonical.split("/")[1] + "-" + tag[1:] + ".zip"
            matches = [a for a in r.get("assets", []) if isinstance(a, dict) and a.get("name") == expected]
            if len(matches) != 1:
                return None
            a = matches[0]
            url = root + "/releases/download/" + tag + "/" + expected
            if a.get("browser_download_url") != url or a.get("state") != "uploaded":
                return None
            digest, size = a.get("digest"), a.get("size")
            if not isinstance(digest, str) or not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                return None
            if type(size) is not int or not 0 < size <= 1024**3:
                return None
            return {"id": tag, "tag_name": tag, "draft": False, "prerelease": False,
                    "assets": [{"id": expected, "name": expected, "browser_download_url": url,
                                "digest": digest, "size": size}],
                    "repository": canonical, "release_url": root + "/releases/tag/" + tag,
                    "notes": "", "notes_truncated": False}
        except (ValueError, OSError, TypeError, KeyError):
            return None

    def releases(self, repo, refresh=False, plugins=None):
        from .github_web import PublicGitHub
        latest = self._deckbild_latest(repo, refresh)
        try:
            releases = PublicGitHub(self.state).releases(repo, refresh, plugins)
        except (ValueError, OSError):
            if latest is None:
                raise
            return [latest]
        if latest is not None:
            releases = [latest] + [r for r in releases if r.get("tag_name") != latest["tag_name"]]
        return releases''')
replace('    def release_page(self, repo, after=None, refresh=False):\n        from .github_web import PublicGitHub\n\n        return PublicGitHub(self.state).release_page(repo, after, refresh)', '''    def release_page(self, repo, after=None, refresh=False):
        from .github_web import PublicGitHub
        latest = self._deckbild_latest(repo, refresh) if after is None else None
        try:
            page = PublicGitHub(self.state).release_page(repo, after, refresh)
        except (ValueError, OSError):
            if latest is None:
                raise
            return {"releases": [latest], "next": None}
        if latest is not None:
            page = {**page, "releases": [latest] + [r for r in page["releases"]
                     if r.get("tag_name") != latest["tag_name"]]}
        return page''')
p.write_text(s)
# Distinguish the explicitly installed unofficial fix from the original 0.2.6.
import json
for name in ("package.json","plugin.json"):
    f=root/name
    obj=json.loads(f.read_text())
    assert obj["version"]=="0.2.6"
    obj["version"]="0.2.7"
    f.write_text(json.dumps(obj,indent=2)+"\n")
