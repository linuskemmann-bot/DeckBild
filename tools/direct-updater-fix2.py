"""Extend the previous unofficial 0.2.6 compatibility build, preserving upstream identity."""
import copy
import difflib
import hashlib
import io
import json
import pathlib
import tarfile
import zipfile

BASE = pathlib.Path("/tmp/ddu")
OUT = BASE / "out"
OUT.mkdir(exist_ok=True)
old_zip = BASE / "Decky-Direct-Updater-Fix.zip"
old_tar = BASE / "Direct-Updater-Fix-source.tar.gz"
new_zip = OUT / "Decky-Direct-Updater-Fix-r2.zip"
new_tar = OUT / "Direct-Updater-Fix-r2-source.tar.gz"

old = '        or not parsed.path.startswith(f"/{repo}/releases/download/")'
new = '''        or not _same_repository_download_path(parsed.path, repo)'''
helper = '''
def _same_repository_download_path(path, repo):
    """Only GitHub's ASCII owner/repository segments are case-insensitive."""
    from .installed_plugins import repository
    if not isinstance(repo, str) or repository(repo) != repo:
        return False
    parts = path.split("/")
    owner, name = repo.split("/")
    if len(parts) != 7 or parts[0] != "":
        return False
    return (
        parts[1].isascii()
        and parts[2].isascii()
        and parts[1].lower() == owner.lower()
        and parts[2].lower() == name.lower()
        and parts[3:5] == ["releases", "download"]
        and all(part not in ("", ".", "..") for part in parts[5:])
        and all("/" not in urllib.parse.unquote(part) and "\\\\" not in urllib.parse.unquote(part)
                and urllib.parse.unquote(part) not in (".", "..") for part in parts[5:])
    )


'''
# Existing assets are already bound to the selected release and asset by Updater.stage;
# preserve the exact route, original URL, host, HTTPS, query, digest and archive checks.
def patch(data):
    text = data.decode("utf-8")
    assert text.count(old) == 1
    assert text.count("def stage_download(") == 1
    return text.replace(old, new).replace("def stage_download(", helper + "def stage_download(").encode()

with zipfile.ZipFile(old_zip) as src:
    assert src.testzip() is None
    assert len(set(src.namelist())) == len(src.namelist())
    target = "decky-direct-updater/direct_updater/package_validation.py"
    manifest = json.loads(src.read("decky-direct-updater/plugin.json"))
    package = json.loads(src.read("decky-direct-updater/package.json"))
    assert manifest["name"] == "Decky Direct Updater"
    assert manifest["version"] == package["version"] == "0.2.6"
    assert package["name"] == "decky-direct-updater"
    previous = src.read(target)
    modified = patch(previous)
    with zipfile.ZipFile(new_zip, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            dst.writestr(copy.copy(info), modified if info.filename == target else src.read(info))
    with zipfile.ZipFile(new_zip) as dst:
        assert dst.testzip() is None and src.namelist() == dst.namelist()
        assert all(src.read(n) == dst.read(n) for n in src.namelist() if n != target)
        assert dst.read(target) == modified
        dst.extractall(BASE / "installed")

# Publish complete corresponding source of the derivative, including the previous fix.
test = pathlib.Path("tools/test-direct-updater-fix2.py").read_bytes()
with tarfile.open(old_tar, "r:gz") as src:
    members = src.getmembers()
    candidates = [m for m in members if m.isfile() and m.name.endswith("direct_updater/package_validation.py")]
    assert len(candidates) == 1
    target_member = candidates[0]
    assert src.extractfile(target_member).read() == previous, "Previous source and binary disagree"
    with tarfile.open(new_tar, "w:gz") as dst:
        for member in members:
            if member.name == target_member.name:
                member.size = len(modified)
                dst.addfile(member, io.BytesIO(modified))
            else:
                dst.addfile(member, src.extractfile(member) if member.isfile() else None)
        prefix = target_member.name.removesuffix("direct_updater/package_validation.py")
        info = tarfile.TarInfo(prefix + "test_direct_updater_fix2.py")
        info.mode = 0o644
        info.size = len(test)
        dst.addfile(info, io.BytesIO(test))
with tarfile.open(new_tar, "r:gz") as src:
    src.extractall(BASE / "source", filter="data")
    assert src.extractfile(target_member.name).read() == modified
(OUT / "fix-r2.patch").write_text("".join(difflib.unified_diff(
    previous.decode().splitlines(True), modified.decode().splitlines(True),
    "a/direct_updater/package_validation.py", "b/direct_updater/package_validation.py")))
(OUT / "test_direct_updater_fix2.py").write_bytes(test)
print("Prior package preserved byte-for-byte apart from the download path validator.")
