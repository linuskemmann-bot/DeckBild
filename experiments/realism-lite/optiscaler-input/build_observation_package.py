"""Package the independently built passive FSR observer, not a visual alpha.

No device or Steam path is accessed by this builder. Base and CI artifact are
pinned independently; preserve the managed library transaction and rollback.
"""
import argparse
import ast
import hashlib
import json
import re
import stat
import struct
import zipfile
from pathlib import Path, PurePosixPath

BASE_SHA = "3e51a4743b183f9e1e5e281d30f1135c66e0534775a26ed068659a3131255cb7"
REVIEW_SHA = "f161555936d70bd343c56cb23dc1b6f0d8549f42ba730a7f4ade5d3b05c1a20a"
HOST = "78f6e2aa6cbcafa3eb6068f12ce20a832c81af16"
UPSTREAM = "90d9568d576d93ebb2d6c1c207596d21e9900651"
RUN = "46920950725"
VERSION = "0.3.74"
SCALES = '("fsr3", "fsr4")'
ACTIVE_FLAGS = ("DECKBILD_REALISM_AUTO_MODEL=1", "DECKBILD_REALISM_GPU_TIMING=1",
                "DECKBILD_REALISM_NATIVE_STAGE=effect", "DECKBILD_REALISM_PREVIEW_SDR=1")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError("unexpected base anchor: " + repr(old[:120]))
    return s.replace(old, new, 1)

def entries(z, prefix=None):
    found = {}
    total = 0
    for i in z.infolist():
        p = PurePosixPath(i.filename)
        if (p.is_absolute() or ".." in p.parts or "\\" in i.filename or
            not p.parts or (prefix and p.parts[0] != prefix) or
            stat.S_ISLNK(i.external_attr >> 16) or
            i.filename in found):
            raise ValueError("unsafe archive entry")
        found[i.filename] = i
        total += i.file_size
        if total > 1024**3 or len(found) > 20000:
            raise ValueError("archive limit")
    if z.testzip() is not None:
        raise ValueError("archive CRC")
    return found

def observer(review):
    raw = review.read_bytes()
    if sha(raw) != REVIEW_SHA:
        raise ValueError("unapproved review artifact")
    with zipfile.ZipFile(review) as z:
        names = entries(z)
        e = json.loads(z.read("evidence.json").decode("utf-8-sig"))
        if (e.get("purpose") != "passive_review_only" or e.get("upstream") != UPSTREAM or
            e.get("host_commit") != HOST or e.get("actual_game_route") is not False or
            e.get("runtime_approved") is not False):
            raise ValueError("unexpected review evidence")
        dll = z.read("OptiScaler.dll")
        expected = z.read("OptiScaler.sha256").decode("ascii").strip()
        if sha(dll) != expected or len(dll) > 128*1024**2 or dll[:2] != b"MZ":
            raise ValueError("binary hash or format")
        off = struct.unpack_from("<I", dll, 60)[0]
        if (not 64 <= off <= 1024**2 or dll[off:off+4] != b"PE\0\0" or
            struct.unpack_from("<H", dll, off+4)[0] != 0x8664 or
            not struct.unpack_from("<H", dll, off+22)[0] & 0x2000 or
            struct.unpack_from("<H", dll, off+24)[0] != 0x20b):
            raise ValueError("not a Windows x64 DLL")
        return dll, expected

def backend(src):
    # Reuse the previous managed library route, not its native present effect.
    src = once(src, 'or (scale not in SCALE and scale != "stock"):', 'or scale not in ' + SCALES + ':')
    src = once(src, 'and (scale in SCALE or scale == "stock")):', 'and scale in ' + SCALES + '):')
    src = once(src, 'from realism_pin import DUAL_MODEL_CI', 'from realism_pin import PASSIVE_CI')
    src = once(src, 'if DUAL_MODEL_CI is not True:', 'if PASSIVE_CI is not True:')
    src = once(src, 'Automatische Realism-Modellauswahl nicht freigegeben.', 'FSR-Beobachter nicht freigegeben.')
    src = once(src, 'from realism_profile_policy import select_auto_model\n                entry = select_auto_model(entries, appid, fg, realism_version, confirmed=True, auto_color=True, external_fg_off=True, hud_accepted=True, approved_id=ID, dual_host_verified=True)',
               'from realism_profile_policy import select\n                entry = select(entries, appid, fg, realism_version, confirmed=True, sdr=True, external_fg_off=True, hud_accepted=True, approved_id=ID)')
    for flag in ACTIVE_FLAGS[:2]:
        src = once(src, '            if realism_version is not None:\n                launch = "' + flag + ' " + launch\n', '')
    # The stock path is disallowed at both the RPC and the internal entry;
    # remove its effect launch too. Older stock profiles can still be reset.
    src = once(src, '                launch = "DECKBILD_REALISM_NATIVE_STAGE=effect " + " ".join(k+"="+v for k,v in native_env.items()) + " WINEDLLOVERRIDES=dxgi=n,b " + launch',
               '                raise ValueError("Nur verwalteter FSR-Diagnosepfad erlaubt.")')
    src = once(src, 'Nur bestätigter Witcher-DX12-Farbraumtest ohne Frame Generation; HUD-Farben können sich ändern.',
               'Nur bestätigte Witcher-DX12-FSR-Diagnose ohne Frame Generation; kein Bildeffekt.')
    if any(f in src for f in ACTIVE_FLAGS):
        raise ValueError("active flag survived")
    if src.count('launch = "DECKBILD_REALISM_INSPECT=1 " + launch') != 1:
        raise ValueError("missing single passive launch")
    # Apply logging values to the managed profile template only; the stable
    # library's template remains immutable. Upstream truncates its log at open.
    anchor = '            template = (source_dir / "OptiScaler.ini").read_bytes()'
    src = once(src, anchor, anchor + '''
            if realism_version is not None:
                import re as observation_re
                for key, value in ((b"LogToFile", b"true"), (b"LogLevel", b"2"),
                                   (b"LogFileName", b"DeckBildFSRObservation.log")):
                    template, count = observation_re.subn(
                        rb"(?mi)^([ \\t]*" + key + rb"[ \\t]*=)[^\\r\\n]*",
                        lambda m: m.group(1) + value, template)
                    if count != 1:
                        raise ValueError("FSR-Diagnose: unbekannte Logging-Vorlage.")
'''.rstrip())
    ast.parse(src)
    return src

def ui(src):
    src = once(src, '"Realism ausschalten" : "Realism-Test aktivieren"',
               '"FSR-Diagnose ausschalten" : "FSR-Diagnose aktivieren"')
    src = once(src, '"Ändere Realism-Testprofil …"', '"Ändere FSR-Diagnoseprofil …"')
    # Both menu eligibility lists occur in the v0.3.73 card, not other cards.
    src = once(src, '![\"stock\",\"auto\",\"fsr2\",\"fsr3\",\"fsr4\",\"xess\"].includes(scale) || fg',
               '![\"fsr3\",\"fsr4\"].includes(scale) || fg')
    src = once(src, '![\"stock\",\"auto\",\"fsr2\",\"fsr3\",\"fsr4\",\"xess\"].includes(scale)\n                ? note("Für Realism Spielstandard, Auto, FSR 2/3/4 oder XeSS wählen."',
               '![\"fsr3\",\"fsr4\"].includes(scale)\n                ? note("Für FSR-Diagnose FSR 3.1 oder FSR 4 wählen."')
    src = once(src, 'Testprofil eingerichtet · GPU-Aktivität nicht bestätigt. Spielstandard + Aus stellt das ursprüngliche Profil wieder her.',
               'FSR-Diagnose eingerichtet · kein neuer Bildeffekt. Ausschalten stellt das reguläre Profil wieder her.')
    src = once(src, 'Für Realism Frame Generation ausschalten.', 'Für FSR-Diagnose Frame Generation ausschalten.')
    src = once(src, 'Realism · Spielstandard / DX12, interne und externe FG aus. SDR/HDR automatisch. Aktivitätsnachweis in DeckBild Lab ab 0.4.19; 120 Bilder Anlauf nach Ladepausen; nach Update Realism aus- und wieder einschalten. Der Testknopf bestätigt diese Bedingungen.',
               'Nur Witcher 3 DX12 · FSR 3.1/4 · interne und externe FG aus. Beobachtet die FSR-Anbindung, verändert keine Renderbilder. Lokales Diagnoselog; kein Upload.')
    return src

def build(base, review, output):
    if sha(base.read_bytes()) != BASE_SHA:
        raise ValueError("unexpected base archive")
    dll, digest = observer(review)
    output.mkdir(parents=True, exist_ok=False)
    ident = "realism-0.9.5-" + digest[:12]
    changes = {}
    root = "DeckBild/"
    with zipfile.ZipFile(base) as old:
        original = entries(old, "DeckBild")
        support = old.read(root + "realism/support-manifest.json")
        changes[root+"py_modules/realism_pin.py"] = (
            f"ID={ident!r}\nDLL_SHA={digest!r}\nORIGIN={'https://github.com/linuskemmann-bot/DeckBild/actions/runs/'+RUN!r}\n"
            f"SUPPORT_SHA={sha(support)!r}\nPASSIVE_CI=True\n").encode()
        changes[root+"realism/OptiScaler.dll"] = dll
        changes[root+"realism/candidate.json"] = json.dumps({
            "schema": 1, "component_id": ident, "channel": "passive-observation-only",
            "dll_sha256": digest, "upstream_commit": UPSTREAM, "experiment_commit": HOST,
            "default_enabled": False, "actual_game_route": False, "runtime_approved": False,
            "model_execution": False, "installation_approved": False,
            "app_id": "292030", "requires_external_fg_off": True
        }, indent=2).encode()
        changes[root+"realism/README.txt"] = (
            "Passive FSR observation review only. No neural rendering or new visual effect. "
            "Witcher 3 DX12, FSR 3.1/4, internal/external FG off, explicit opt-in. "
            "The original managed profile transaction and normal Apply/reset remain available. "
            "Never distribute raw game logs; reduce a fresh single-session log with game_observation.py. "
            "No device or runtime approval. Do not treat this as an updater release.\n").encode()
        changes[root+"main.py"] = backend(old.read(root+"main.py").decode("utf-8-sig")).encode()
        changes[root+"dist/index.js"] = ui(old.read(root+"dist/index.js").decode("utf-8-sig")).encode()
        for name in ("package.json","plugin.json"):
            path = root+name
            meta = json.loads(old.read(path))
            if meta.get("version") != "0.3.73":
                raise ValueError("unexpected package version")
            meta["version"] = VERSION
            changes[path] = (json.dumps(meta, indent=2)+"\n").encode()
        if not set(changes) <= set(original):
            raise ValueError("missing base files")
        target = output / ("DeckBild-"+VERSION+"-FSR-observation-CI.zip")
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as new:
            for name, info in original.items():
                new.writestr(info, changes[name] if name in changes else old.read(info))
        with zipfile.ZipFile(target) as new:
            assert set(entries(new,"DeckBild")) == set(original)
            assert {k for k in original if old.read(k) != new.read(k)} == set(changes)
            assert sha(new.read(root+"realism/OptiScaler.dll")) == digest
            for name in new.namelist():
                if name.endswith(".py"):
                    ast.parse(new.read(name).decode("utf-8-sig"))
            new.extractall(output/"fixture")
        (output/"candidate.json").write_bytes(changes[root+"realism/candidate.json"])
        (output/"SHA256SUMS").write_text(sha(target.read_bytes())+"  "+target.name+"\n")
        print("passive_candidate_package_built", target, digest)
    return target

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    for arg in ("base","review","output"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    build(a.base,a.review,a.output)
