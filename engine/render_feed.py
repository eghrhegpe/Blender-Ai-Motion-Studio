"""Feed the encoder, with optional measurements that do not alter the RGB stream."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import subprocess
import time


def feed_frames(make_frame, count, pipe, progress, *, interval=300, stats=None):
    if stats is not None:
        stats.update(frame_s=0.0, rgb_bytes_s=0.0, pipe_write_s=0.0)
    for n in range(count):
        if stats is None:
            pipe.write(make_frame(n).tobytes())
        else:
            t0 = time.perf_counter()
            frame = make_frame(n)
            t1 = time.perf_counter()
            raw = frame.tobytes()
            t2 = time.perf_counter()
            pipe.write(raw)
            t3 = time.perf_counter()
            stats["frame_s"] += t1 - t0
            stats["rgb_bytes_s"] += t2 - t1
            stats["pipe_write_s"] += t3 - t2
        done = n + 1
        if done % interval == 0 or done == count:
            progress(done)


def _feed_overlapped(make_frame, count, pipe, progress, writer, stats, interval=300):
    """Overlap one pipe writer and a one-frame queue with the caller's renderer."""
    pending = deque()
    if stats is not None:
        stats.update(frame_s=0., rgb_bytes_s=0., pipe_write_s=0.,
                     pipe_wait_s=0., pipe_pending_peak=0)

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
        if len(pending) == 2:
            finish()
        pending.append((n + 1, writer.submit(send, raw)))
        if stats is not None:
            stats["pipe_pending_peak"] = max(stats["pipe_pending_peak"], len(pending))
    while pending:
        finish()


def feed_encoder(command, make_frame, count, progress, *, stats=None, overlap=False):
    """Feed, close and reap one encoder before its output can be consumed."""
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    writer = None
    try:
        if overlap:
            writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="motion-encoder")
            _feed_overlapped(make_frame, count, process.stdin, progress, writer, stats)
        else:
            feed_frames(make_frame, count, process.stdin, progress, stats=stats)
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
