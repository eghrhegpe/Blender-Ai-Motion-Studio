"""Feed the encoder, with optional measurements that do not alter the RGB stream."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import hashlib
import os
import subprocess
import time


def encoder_overlap_enabled(environ=None):
    """Overlap the encoder writer by default; MOTION_STUDIO_ENCODER_OVERLAP=0 opts out."""
    env = os.environ if environ is None else environ
    return env.get("MOTION_STUDIO_ENCODER_OVERLAP", "1") != "0"


ENCODE_PROFILES = {
    # name: (x264 preset, crf) — measured on a 4-core CPU-only host
    "final": ("veryfast", 15),
    "fast": ("ultrafast", 18),
}


def encode_profile(environ=None):
    """Return (preset, crf) for the current film; MOTION_STUDIO_ENCODE names a profile.

    Both values may be overridden individually with MOTION_STUDIO_ENCODE_PRESET and
    MOTION_STUDIO_ENCODE_CRF, which win over the profile. Unknown profile names or a
    non-numeric CRF are ignored rather than failing the render.
    """
    env = os.environ if environ is None else environ
    name = env.get("MOTION_STUDIO_ENCODE", "final").strip().lower()
    preset, crf = ENCODE_PROFILES.get(name, ENCODE_PROFILES["final"])
    preset = env.get("MOTION_STUDIO_ENCODE_PRESET", "").strip() or preset
    try:
        crf = float(env.get("MOTION_STUDIO_ENCODE_CRF", ""))
    except ValueError:
        pass
    return preset, crf


def _hash_frame(raw, hashes, stats):
    if hashes is None:
        return
    started = time.perf_counter() if stats is not None else 0.0
    hashes.append(hashlib.sha256(raw).hexdigest())
    if stats is not None:
        stats["raw_hash_s"] += time.perf_counter() - started


def feed_frames(make_frame, count, pipe, progress, *, interval=300, stats=None, frame_hashes=None):
    if stats is not None:
        stats.update(frame_s=0.0, rgb_bytes_s=0.0, pipe_write_s=0.0)
        if frame_hashes is not None:
            stats["raw_hash_s"] = 0.0
    for n in range(count):
        if stats is None:
            raw = make_frame(n).tobytes()
            _hash_frame(raw, frame_hashes, None)
            pipe.write(raw)
        else:
            t0 = time.perf_counter()
            frame = make_frame(n)
            t1 = time.perf_counter()
            raw = frame.tobytes()
            t2 = time.perf_counter()
            _hash_frame(raw, frame_hashes, stats)
            pipe.write(raw)
            t3 = time.perf_counter()
            stats["frame_s"] += t1 - t0
            stats["rgb_bytes_s"] += t2 - t1
            stats["pipe_write_s"] += t3 - t2
        done = n + 1
        if done % interval == 0 or done == count:
            progress(done)


def _feed_overlapped(make_frame, count, pipe, progress, writer, stats, interval=300,
                     frame_hashes=None):
    """Overlap one pipe writer and a one-frame queue with the caller's renderer."""
    pending = deque()
    if stats is not None:
        stats.update(frame_s=0., rgb_bytes_s=0., pipe_write_s=0.,
                     pipe_wait_s=0., pipe_pending_peak=0)
        if frame_hashes is not None:
            stats["raw_hash_s"] = 0.0

    def send(raw):
        started = time.perf_counter() if stats is not None else 0.
        if pipe.write(raw) != len(raw):
            raise OSError("Encoder accepted a partial RGB frame")
        return time.perf_counter() - started if stats is not None else 0.

    def finish():
        done, result = pending.popleft()
        started = time.perf_counter() if stats is not None else 0.
        elapsed = result.result()
        if stats is not None:
            stats["pipe_write_s"] += elapsed
            stats["pipe_wait_s"] += time.perf_counter() - started
        if done % interval == 0 or done == count:
            progress(done)

    for n in range(count):
        while pending and pending[0][1].done():
            finish()
        t0 = time.perf_counter() if stats is not None else 0.
        frame = make_frame(n)
        t1 = time.perf_counter() if stats is not None else 0.
        raw = frame.tobytes()
        if stats is not None:
            stats["frame_s"] += t1 - t0
            stats["rgb_bytes_s"] += time.perf_counter() - t1
        _hash_frame(raw, frame_hashes, stats)
        if len(pending) == 2:
            finish()
        pending.append((n + 1, writer.submit(send, raw)))
        if stats is not None:
            stats["pipe_pending_peak"] = max(stats["pipe_pending_peak"], len(pending))
    while pending:
        finish()


_F_SETPIPE_SZ = 1031


def widen_pipe(stream, environ=None):
    """Ask the kernel for a larger pipe buffer, best effort; return the granted size in bytes.

    Linux pipes default to 64 KiB, so a 3.5 MB RGB frame arrives at the encoder as ~56
    separate writes. MOTION_STUDIO_PIPE_BYTES sets the request (default 1 MiB); 0 keeps the
    default. Platforms without F_SETPIPE_SZ, or a lower /proc/sys/fs/pipe-max-size, keep
    whatever the kernel allows instead of failing the render.
    """
    env = os.environ if environ is None else environ
    try:
        size = int(env.get("MOTION_STUDIO_PIPE_BYTES", str(1 << 20)))
    except ValueError:
        size = 1 << 20
    if size <= 0:
        return 0
    try:
        import fcntl
        return fcntl.fcntl(stream.fileno(), _F_SETPIPE_SZ, size)
    except (ImportError, OSError, TypeError, ValueError, AttributeError):
        return 0


def feed_encoder(command, make_frame, count, progress, *, stats=None, overlap=False,
                 frame_hashes=None):
    """Feed, close and reap one encoder before its output can be consumed."""
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    pipe_bytes = widen_pipe(process.stdin)
    if stats is not None:
        stats["pipe_bytes"] = pipe_bytes
    writer = None
    try:
        if overlap:
            writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="motion-encoder")
            _feed_overlapped(make_frame, count, process.stdin, progress, writer, stats,
                             frame_hashes=frame_hashes)
        else:
            feed_frames(make_frame, count, process.stdin, progress, stats=stats,
                        frame_hashes=frame_hashes)
        if stats is not None:
            started = time.perf_counter()
        process.stdin.close()
        status = process.wait()
    except BaseException:
        # A producer or pipe failure must not leave an encoder waiting for
        # input. Cleanup of an already-dead child must not hide that failure.
        with suppress(OSError):
            process.kill()
        if writer is not None:
            # Killing first unblocks write. Closing a BufferedWriter from the
            # caller before this join can contend for the active write lock.
            writer.shutdown(wait=True, cancel_futures=True)
            writer = None
        for action in (process.stdin.close, process.wait):
            with suppress(OSError):
                action()
        raise
    finally:
        if writer is not None:
            writer.shutdown(wait=True)
    if status:
        raise subprocess.CalledProcessError(status, command)
    if stats is not None:
        stats["encoder_drain_s"] = time.perf_counter() - started
