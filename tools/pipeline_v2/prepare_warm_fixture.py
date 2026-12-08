"""Rebuild only repeated measurement callers from exact qualified shader headers.

The production DLLs are neither copied nor executed. The existing immutable
review archives are verified before extracting the three required headers.
"""
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from native_build import fetch, pin, require, sha, SRC
from warm_fixture import PROFILES

PLAN = Path(__file__).with_name("warm-build-plan.json")
HEADERS = ("deckbild-precompiled.h", "deckbild-qualified-weights.h", "runway-host-recorder.h")
EXTRA = ("model.json", "alpha-native-review-abi.h", "evidence.json")


def main():
    m = json.loads(PLAN.read_bytes())
    require(set(m) == {"schema", "profile", "contract", "sdk_revision", "reference",
                       "candidate", "candidate_id", "runtime_approved", "physical_game_approved"},
            "plan fields")
    require(m["schema"] == "deckbild-warm-build-plan-v1" and m["profile"] in PROFILES and
            m["contract"] == "v11-fp32-11x16-dilation-1-4" and
            m["runtime_approved"] is False and m["physical_game_approved"] is False,
            "fixture-only plan")
    require(re.fullmatch(r"[a-z0-9-]{1,48}", m["candidate_id"]), "candidate id")
    require(subprocess.check_output(["git", "-C", "ffx-sdk", "rev-parse", "HEAD"],
            text=True).strip() == m["sdk_revision"], "SDK pin")
    dest = Path("warm-build").resolve()
    dest.mkdir()
    evidence = {"schema": "deckbild-warm-inputs-v1", "plan_sha256": sha(PLAN),
                "profile": m["profile"], "candidate_id": m["candidate_id"],
                "runtime_approved": False, "inputs": {}}
    invariant = {}
    for key in ("reference", "candidate"):
        p = m[key]
        pin(p)
        archive = dest / (key + ".zip")
        fetch(p, archive)
        src = dest / key
        shutil.copytree(SRC, src)
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            require(len(names) <= 512 and len(set(names)) == len(names), "archive entries")
            for n in HEADERS + EXTRA:
                require(n in names and 0 < z.getinfo(n).file_size <= 64 * 1024 * 1024,
                        "missing or excessive pinned file " + n)
            e = json.loads(z.read("evidence.json").decode("utf-8-sig"))
            require(e["host_commit"] == p["revision"] and e["actual_game_route"] is False and
                    e["runtime_approved"] is False, "native review identity")
            same = (z.read("deckbild-qualified-weights.h"), z.read("alpha-native-review-abi.h"),
                    json.loads(z.read("model.json")))
            if key == "reference":
                invariant = same
            else:
                require(same == invariant, "changed model or ABI: use separate numerical contract")
            for n in HEADERS:
                (src / n).write_bytes(z.read(n))
        archive.unlink()
        evidence["inputs"][key] = {"artifact": p["artifact"], "revision": p["revision"],
                                    "archive_sha256": p["sha256"],
                                    "headers": {n: sha(src / n) for n in HEADERS}}
    require(evidence["inputs"]["reference"]["headers"]["deckbild-precompiled.h"] !=
            evidence["inputs"]["candidate"]["headers"]["deckbild-precompiled.h"],
            "candidate has no distinct shader bytecode")
    (dest / "input-evidence.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    print("V2_WARM_INPUTS_VERIFIED", m["candidate_id"], flush=True)


if __name__ == "__main__":
    main()
