"""Per-course run lock that also works across containers sharing the workspace.

fcntl.flock only coordinates processes on one kernel/FUSE client; the cloud VM mounts
/home/user through a separate FUSE client per container, so two runs can both "hold"
the same advisory lock and later corrupt each other's staging files. The lock file is
therefore created with O_CREAT|O_EXCL (atomic on the shared volume), refreshed by a
heartbeat while held, and abandoned locks are taken over after STALE_SECONDS.
"""
from pathlib import Path
import contextlib
import json
import os
import socket
import threading
import time
import uuid

HEARTBEAT_SECONDS = 10
STALE_SECONDS = 45


class LockHeld(RuntimeError):
    """Raised when another live studio run owns the course lock."""


def _describe(path):
    try:
        info = json.loads(path.read_text(encoding="utf8"))
        return f"pid {info['pid']} {info['action']} started {info['clock']} on {info['host']}"
    except (OSError, ValueError, KeyError, TypeError):
        return "lock held"


def _pid_namespace():
    try:
        return os.readlink("/proc/self/ns/pid")
    except OSError:
        return None


def _same_namespace_owner_dead(info):
    """True only when the lock belongs to a dead process in this same PID namespace."""
    if not isinstance(info, dict):
        return False
    namespace = _pid_namespace()
    if not namespace or info.get("pidns") != namespace:
        return False
    try:
        os.kill(int(info["pid"]), 0)
    except ProcessLookupError:
        return True
    except (PermissionError, ValueError, TypeError):
        return False
    return False


@contextlib.contextmanager
def course_lock(path, course, action):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    payload = json.dumps(dict(
        pid=os.getpid(), action=action, clock=time.strftime("%H:%M:%S"),
        started=time.time(), host=socket.gethostname(), pidns=_pid_namespace(), token=token,
    )).encode("utf8")
    acquired = False
    for attempt in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            try:
                age = time.time() - path.stat().st_mtime
                info = json.loads(path.read_text(encoding="utf8"))
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                info = None
            abandoned = age > STALE_SECONDS or _same_namespace_owner_dead(info)
            if abandoned and attempt == 0:
                stale = path.with_name(f".{path.name}.stale-{token}")
                try:
                    os.replace(path, stale)
                    stale.unlink()
                    continue
                except OSError:
                    pass
            raise LockHeld(f"Another studio run is using {course} right now ({_describe(path)}); wait for it to finish")
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        acquired = True
        break
    if not acquired:
        raise LockHeld(f"Another studio run is using {course} right now ({_describe(path)}); wait for it to finish")

    stop = threading.Event()

    def beat():
        while not stop.wait(HEARTBEAT_SECONDS):
            try:
                os.utime(path, None)
            except OSError:
                return

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1)
        try:
            if json.loads(path.read_text(encoding="utf8")).get("token") == token:
                path.unlink()
        except (OSError, ValueError, AttributeError):
            pass