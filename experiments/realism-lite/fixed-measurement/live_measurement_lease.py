"""Short-lived local measurement capability. Never export path or token contents."""
import os,re,stat,time
from pathlib import Path
NAME="DeckBildLiveMeasurement.lease"
TTL=12
PAT=re.compile(rb"DBLIVE1 ([a-f0-9]{32}) ([0-9]{11})\n")
def require(ok):
    if not ok:raise ValueError("live_lease_conflict")
def directory(target):
    p=Path(target);require(p.resolve(strict=True)==p)
    fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:require(os.fstat(fd).st_uid==os.geteuid())
    except BaseException:os.close(fd);raise
    return fd
def existing(dfd):
    fd=os.open(NAME,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
    try:
        s=os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o077 and s.st_size==53)
        raw=os.read(fd,54);m=PAT.fullmatch(raw);require(m is not None)
        return fd,s,m
    except BaseException:os.close(fd);raise
def same(dfd,s):
    t=os.stat(NAME,dir_fd=dfd,follow_symlinks=False)
    require((t.st_dev,t.st_ino)==(s.st_dev,s.st_ino) and t.st_nlink==1)
def renew(target,run,now=None):
    require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    now=int(time.time()) if now is None else now
    raw=f"DBLIVE1 {run} {now+TTL:011d}\n".encode();require(len(raw)==53 and PAT.fullmatch(raw))
    dfd=directory(target)
    try:
        try:fd,s,m=existing(dfd)
        except FileNotFoundError:
            fd=os.open(NAME,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dfd)
            try:
                require(os.write(fd,raw)==len(raw));os.fsync(fd)
            finally:os.close(fd)
            return
        try:
            require(m[1].decode()==run or int(m[2])<=now)
            same(dfd,s)
            # Fixed-length write; incomplete reads fail closed in the consumer.
            require(os.pwrite(fd,raw,0)==len(raw));os.fsync(fd)
        finally:os.close(fd)
    finally:os.close(dfd)
def revoke(target,run):
    dfd=directory(target)
    try:
        try:fd,s,m=existing(dfd)
        except FileNotFoundError:return
        try:
            require(m[1].decode()==run);same(dfd,s);os.unlink(NAME,dir_fd=dfd)
        finally:os.close(fd)
    finally:os.close(dfd)
