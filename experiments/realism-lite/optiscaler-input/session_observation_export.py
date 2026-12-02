"""Read one explicitly requested, fresh passive Witcher DX12 session report.
No network, no raw-log export, no recursive search, no game writes.
"""
import os
import stat
import time
from pathlib import Path
from game_observation import MAX_BYTES, reduce

LOG_NAME = "DeckBildFSRObservation.log"
MAX_AGE_NS = 30 * 60 * 1_000_000_000

def capture(target, started_ns, now_ns=None):
    if type(started_ns) is not int or started_ns <= 0:
        raise ValueError("Keine bestätigte FSR-Diagnosesitzung.")
    now_ns = time.time_ns() if now_ns is None else now_ns
    if not started_ns <= now_ns:
        raise ValueError("Ungültige Sitzungszeit.")
    target = Path(target)
    if target.resolve(strict=True) != target:
        raise ValueError("Spielordner nicht eindeutig.")
    dfd = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        owner = os.fstat(dfd).st_uid
        fd = os.open(LOG_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
        with os.fdopen(fd, "rb") as f:
            before = os.fstat(f.fileno())
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != owner or
                before.st_nlink != 1 or not 0 < before.st_size <= MAX_BYTES or
                not started_ns <= before.st_mtime_ns <= now_ns or
                now_ns - before.st_mtime_ns > MAX_AGE_NS):
                raise ValueError("Kein frisches, eindeutiges FSR-Diagnoselog.")
            raw = f.read(MAX_BYTES + 1)
            after = os.fstat(f.fileno())
            latest = os.stat(LOG_NAME, dir_fd=dfd, follow_symlinks=False)
            key = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            if len(raw) != before.st_size or key(before) != key(after) or key(before) != key(latest):
                raise ValueError("Diagnoselog wurde während des Lesens geändert.")
    finally:
        os.close(dfd)
    if not raw.endswith(b"\n"):
        raise ValueError("Diagnoselog nicht vollständig geschrieben.")
    report = reduce(raw)
    if not report["samples"]["actual_fsr_before_dispatch"]:
        raise ValueError("Kein FSR-Backend beobachtet; DX12 und FSR-Auswahl prüfen.")
    # Valid allowlisted samples remain useful; never silently claim full coverage.
    # Invalid rows are discarded, not exported. A missing backend still fails.
    return report
