"""Verify the isolated WARP fault fixture, not runtime/game approval."""
import hashlib
import json
import re
import sys
from pathlib import Path

EXPECTED = (
    "DECKBILD_RESEARCH_V11_SCHEDULED_9",
    "DB_V11_RECORDED DB_V11_pack",
    "DB_V11_FAULT_INJECTED stem",
    "DB_V11_QUEUE_ABORT skipped=",
    "DB_V11_QUEUE_CLEARED pending=0",
    "DB_V11_CONTEXT_FAULT_LATCHED",
    "DB_V11_OWNER_DISCARD runtime_error=1 retry_denied=1 submitted=0 destroyed=1",
    "DECKBILD_RESEARCH_V11_BYPASS",
    "SOURCE_FRAME 1 reset=1 retired=1 input_unchanged=1",
    "V2_SOURCE_V11_FAULT_FIXTURE_PASS discarded=1 recovery=1 fixture_only=1 runtime_approved=0",
)
PREFIXES = ("DECKBILD_RESEARCH_V11_", "DB_V11_RECORDED ", "DB_V11_FAULT_",
            "DB_V11_QUEUE_", "DB_V11_CONTEXT_FAULT_", "DB_V11_OWNER_",
            "SOURCE_FRAME ", "V2_SOURCE_V11_FAULT_FIXTURE_PASS")
def require(ok, why):
    if not ok:
        raise ValueError(why)
def verify_log(log):
    require("adapter_vendor=5140" in log and "physical_amd_requested=0" in log
            and "source_provider=3.1.4" in log, "fixture identity")
    rows = [line for line in log.splitlines() if line.startswith(PREFIXES)]
    require(len(rows) == len(EXPECTED), "marker count")
    require(rows[:3] == list(EXPECTED[:3]) and rows[4:] == list(EXPECTED[4:]),
            "marker sequence")
    m = re.fullmatch(r"DB_V11_QUEUE_ABORT skipped=(\d+)", rows[3])
    require(m is not None and 14 <= int(m[1]) <= 16, "remaining native/model jobs")
    return int(m[1])
def main(root):
    root = Path(root)
    log = (root / "fault-64.log").read_bytes()
    skipped = verify_log(log.decode("utf-8-sig"))
    build = json.loads((root / "fault-build.json").read_text(encoding="utf-8-sig"))
    normal = json.loads((root / "build.json").read_text(encoding="utf-8-sig"))
    require(build["normal_sha256"] == normal["candidate_sha256"], "normal binding")
    require(build["fault_sha256"] != build["normal_sha256"], "fault binding")
    require(build["normal_backend_sha256"] != build["fault_backend_sha256"], "source variant")
    require(all(re.fullmatch(r"[a-f0-9]{64}", build[k]) for k in
                ("normal_sha256", "fault_sha256", "normal_backend_sha256", "fault_backend_sha256")), "sha256")
    require(build["compile_time_fault"] == "stem" and build["fixture_only"] is True
            and build["runtime_approved"] is False, "scope")
    result = {"schema": "deckbild-source-v11-fault-v1", "status": "passed",
              "normal_sha256": build["normal_sha256"], "fault_sha256": build["fault_sha256"],
              "log_sha256": hashlib.sha256(log).hexdigest(),
              "skipped_jobs": skipped, "queue_pending": 0, "discarded": True,
              "recovery_retired": True, "fixture_only": True, "runtime_approved": False,
              "physical_game_approved": False}
    (root / "fault.json").write_text(json.dumps(result, indent=2) + "\n")
    print("V2_SOURCE_V11_FAULT_PASS discarded=1 recovery=1 skipped=" + str(skipped))
if __name__ == "__main__":
    main(sys.argv[1])
