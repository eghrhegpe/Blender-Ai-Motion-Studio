"""Feed the encoder, with optional measurements that do not alter the RGB stream."""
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
