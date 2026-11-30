"""Patch upstream 0.2.6 without relaxing repository/tag identity checks."""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/'direct_updater/github_web.py'
s=p.read_text()
def replace(old,new):
    global s
    if s.count(old)!=1:raise RuntimeError('Unexpected upstream source: '+old)
    s=s.replace(old,new)
# Compare only the owner/repository components case-insensitively.
replace('class ReleasePage(HTMLParser):','''def _repo_prefix_match(value, prefix):
    """GitHub owner/repo is case-insensitive; host, route, tag and asset are not."""
    if len(value)<len(prefix):
        return False
    a=urllib.parse.urlsplit(value)
    b=urllib.parse.urlsplit(prefix)
    if a.scheme!=b.scheme or a.netloc!=b.netloc or a.query or a.fragment:
        return False
    x=a.path.split("/")
    y=b.path.split("/")
    return len(x)>=len(y) and x[1:3]==y[1:3] and value.startswith(prefix) or (
        len(x)>=len(y) and [v.lower() for v in x[1:3]]==[v.lower() for v in y[1:3]]
        and a.path[len("/"+"/".join(x[1:3])):].startswith(b.path[len("/"+"/".join(y[1:3])):])
    )


class ReleasePage(HTMLParser):''')
# Simplify the exact path comparison; fixed-length ASCII owner/repo from upstream validation.
replace('if attrs.get("src") == expected:', 'if _repo_prefix_match(attrs.get("src", ""), expected) and len(attrs.get("src", "")) == len(expected):')
replace('and link.path == expected.path.split("/expanded_assets/")[0]', 'and _repo_prefix_match(link.path, expected.path.split("/expanded_assets/")[0])\n                and len(link.path) == len(expected.path.split("/expanded_assets/")[0])')
replace('if source.startswith(self.prefix):','if _repo_prefix_match(source, self.prefix):')
replace('if href.startswith(self.prefix):','if _repo_prefix_match(href, self.prefix):')
# Never reuse a previous 404 for an explicit source verification. Refresh the manifest.
replace('raw = self.text(f"https://raw.githubusercontent.com/{repo}/{encoded}/{path}")','raw = self.text(f"https://raw.githubusercontent.com/{repo}/{encoded}/{path}", refresh=True)')
replace('"_parsed_releases_v4:"','"_parsed_releases_v5:"')
replace('if cached and now - cached["time"] < (60 if refresh else TTL):', 'if cached and not (refresh and cached.get("not_found")) and now - cached["time"] < (60 if refresh else TTL):')
p.write_text(s)
# Preserve upstream identity and version; this is an unofficial replacement build.
