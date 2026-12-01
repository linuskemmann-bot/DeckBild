"""Assemble an isolated DeckBild library fixture from verified upstream and CI builds.

No device installer, no game directory, no modification to an existing library.
Uses DeckBild 0.3.57's actual LibraryStore and installed-entry data contract.
"""
import argparse, importlib, json, os, shutil, sys, tempfile
from pathlib import Path
from deckbild_candidate import digest
from deckbild_candidate import validate
from profile_policy import select

STABLE_SHA="77e3ed76bed04e1fb32bacb5a72799ff172f3da22ed5231c0cf3e84fe6761662"
STABLE_URL="https://github.com/optiscaler/OptiScaler/releases/download/v0.9.5/Optiscaler_0.9.5-final.20261116.7z"

def copy_tree(source,dest):
    source=source.resolve()
    count=0;total=0
    dest.mkdir(parents=True,exist_ok=False)
    for p in sorted(source.rglob("*")):
        if p.is_symlink() or not p.resolve().is_relative_to(source):raise ValueError("unsafe source file")
        out=dest/p.relative_to(source)
        if p.is_dir():
            out.mkdir(exist_ok=True)
        elif p.is_file():
            count+=1;total+=p.stat().st_size
            if count>4096 or total>1024*1024*1024:raise ValueError("source limits exceeded")
            shutil.copyfile(p,out)
        else:raise ValueError("special file")

def test_stage(release_source, upstream_archive, upstream_files, candidate_folder, output, manifest_sha, commit, run_id):
    import zipfile
    if digest(release_source,256*1024*1024) not in ("de22b05403bf81600079cb4db6693d0906c0bb23fee6a9feed3e01540672dc79","9bbc39113f45d908ba4c407d2493bf289603050c1f295db4ff8ddbb34cb0fe1f"):
        raise ValueError("unexpected DeckBild source")
    if digest(upstream_archive,128*1024*1024)!=STABLE_SHA:raise ValueError("upstream hash mismatch")
    output=output.resolve()
    output.mkdir(parents=True,exist_ok=False)
    # This fixture root is freshly created by this command, never an existing library.
    with zipfile.ZipFile(release_source) as z:
        prefix="DeckBild/py_modules/deckyscaler/"
        for info in z.infolist():
            if not info.filename.startswith(prefix) or info.is_dir():continue
            rel=Path(info.filename).relative_to("DeckBild/py_modules")
            if ".." in rel.parts or not info.filename.endswith(".py") or info.file_size>2*1024*1024:continue
            p=output/"modules"/rel;p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(z.read(info))
    result=validate(candidate_folder,manifest_sha,commit)
    ID,DLL_SHA=result["id"],result["dll_sha256"]
    if not str(run_id).isdigit():raise ValueError("invalid run ID")
    # Trusted CI output pins the candidate; never trust its self-reported digest alone.
    (output/"modules/candidate_pin.py").write_text(f"ID={ID!r}\nDLL_SHA={DLL_SHA!r}\nORIGIN={'https://github.com/linuskemmann-bot/DeckBild/actions/runs/'+str(run_id)!r}\n")
    sys.path.insert(0,str(output/"modules"))
    from activate_component import apply as apply_overlay
    apply_overlay(output/"modules")
    sys.path.insert(0,str(output/"modules"))
    from deckyscaler.domain import library
    from deckyscaler.infrastructure.library_store import LibraryStore

    verified=candidate_folder.resolve()
    if result["installation_approved"] is not False:raise ValueError("unexpected candidate")
    # Require exact layout. The upstream archive itself was pinned before extraction.
    upstream_files=upstream_files.resolve()
    required=library.FAMILIES["0.9"]
    if library.missing_files(required,LibraryStore.files_in(upstream_files)):
        raise ValueError("unexpected upstream layout")
    store=LibraryStore(output/"fixture-library")
    stable=library.Installed("stable-0.9.5","stable","0.9.5","20261116","0.9",STABLE_URL,STABLE_SHA,"fixture")
    stable_stage=store.staging(stable.id)
    copy_tree(upstream_files,stable_stage/"files")
    store.commit(stable_stage,stable)
    stable_binary=store.version_dir(stable.id)/"files"/"OptiScaler.dll"
    original=digest(stable_binary,128*1024*1024)
    if original==DLL_SHA:raise ValueError("expected separate original DLL")

    from install_component import install,manifest,installed_entry
    expected=manifest(upstream_files)
    (output/"support-manifest.json").write_text(json.dumps(expected,sort_keys=True),encoding="utf-8")
    try:
        install(store,verified/"OptiScaler.dll",expected,confirmed=False)
    except ValueError:pass
    else:raise ValueError("unconfirmed installation permitted")
    if os.geteuid()==0:raise ValueError("integration must run as non-root user")
    result=install(store,verified/"OptiScaler.dll",expected,confirmed=True)
    if result["state"]!="installed":raise ValueError("installer failed")
    if install(store,verified/"OptiScaler.dll",expected,confirmed=True)["state"]!="already_installed":
        raise ValueError("installer not idempotent")
    experimental=installed_entry()
    if select(library.newest_first(store.installed()),"292030","off")!=stable:
        raise ValueError("experimental component selected by default")
    if select(library.newest_first(store.installed()),"292030","off",ID,confirmed=True,sdr=True,external_fg_off=True,hud_accepted=True,approved_id=ID)!=experimental:
        raise ValueError("explicit selection failed")
    # Register in the disposable fixture using the actual patched source, not a mocked entry.
    from deckyscaler.application.patcher import Patcher
    from deckyscaler.domain import bundle, marker
    p=Patcher(output/"fixture-home")
    p.library=store
    game=output/"fixture-game"
    game.mkdir()
    (game/"witcher3.exe").write_bytes(b"fixture executable")
    (game/"libxess.dll").write_bytes(b"fixture original game runtime")
    original_game={f.name:f.read_bytes() for f in game.iterdir()}
    def require_success(response):
        if response.get("status")!="success":raise ValueError(str(response))
    # Register with the real library transaction and new explicit domain policy.
    if library.parse_entry(library.entry_json(experimental))!=experimental:
        raise ValueError("experimental entry rejected")
    if set(e.id for e in store.installed())!={stable.id,ID}:raise ValueError("registration failed")
    steam_game=marker.SteamGame("292030","Fixture Witcher 3","%command%")
    require_success(p.patch_directory(game,"dxgi.dll",version_id=stable.id,steam_game=steam_game))
    if digest((game/"dxgi.dll").resolve(),128*1024*1024)!=original:raise ValueError("original proxy mismatch")
    if not p._patched_as(game,stable.id,"dxgi.dll"):raise ValueError("original patch not intact")
    wrong_game=marker.SteamGame("42","Other game","%command%")
    if p.patch_directory(game,"dxgi.dll",version_id=ID,steam_game=wrong_game)["status"]!="error":
        raise ValueError("wrong game permitted")
    if not p._patched_as(game,stable.id,"dxgi.dll"):raise ValueError("wrong game changed original")
    require_success(p.patch_directory(game,"dxgi.dll",version_id=ID,steam_game=steam_game))
    if digest((game/"dxgi.dll").resolve(),128*1024*1024)!=DLL_SHA:raise ValueError("experimental proxy mismatch")
    if not p._patched_as(game,ID,"dxgi.dll"):raise ValueError("experimental patch not intact")
    if p.patch_directory(game,"dxgi.dll",steam_game=steam_game)["status"]!="error":
        raise ValueError("implicit selection of experimental profile")
    require_success(p.patch_directory(game,"dxgi.dll",version_id=stable.id,steam_game=steam_game))
    if digest((game/"dxgi.dll").resolve(),128*1024*1024)!=original:raise ValueError("restored proxy mismatch")
    if not p._patched_as(game,stable.id,"dxgi.dll"):raise ValueError("restored patch not intact")
    require_success(p.unpatch_directory(game))
    after={f.name:f.read_bytes() for f in game.iterdir() if f.is_file() and not f.is_symlink()}
    if after!=original_game or set(f.name for f in game.iterdir())!=set(original_game):
        raise ValueError("unpatch did not restore original game fixture")
    store.remove(ID)
    print("Actual DeckBild Patcher: stable -> experiment -> stable -> stock passed.")
    if digest(stable_binary,128*1024*1024)!=original or store.installed()!=[stable]:
        raise ValueError("rollback changed original")
    print(json.dumps({"state":"isolated_library_roundtrip_passed","original_dll_sha256":original,
        "candidate_dll_sha256":DLL_SHA,"actual_library_store":True,"normal_selection_unchanged":True,
        "device_installation":False},sort_keys=True))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("release_source","upstream_archive","upstream_files","candidate_folder","output"):
        p.add_argument(name,type=Path)
    p.add_argument("manifest_sha");p.add_argument("commit");p.add_argument("run_id")
    a=p.parse_args()
    test_stage(a.release_source,a.upstream_archive,a.upstream_files,a.candidate_folder,a.output,a.manifest_sha,a.commit,a.run_id)
