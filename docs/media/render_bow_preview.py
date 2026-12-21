"""Cut the README teaser from the real bow lesson (after blender export.py)."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
FPS = 8
# One-based lesson steps; skip intermediate work rather than faking a continuous take.
BEATS = [(1, 10, 0.65, 0.95), (6, 7, 0.80, 0.95), (8, 15, 0.13, 0.90),
         (9, 21, 0.22, 0.98), (11, 9, 0.55, 0.95)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lesson", type=Path, help="The exported copy of courses/bow/bow.json")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    # The existing lesson renderer consumes its recipe from argv[1].
    sys.argv[:] = [sys.argv[0], str(args.lesson.resolve())]
    sys.path.insert(0, str(ROOT / "engine"))
    from cut import S, at, last, lengths, shot

    expected = ["ADD", "S X 1.5", "CUT", "S Z 0.25", "SUB 2"]
    if [" ".join([S[n-1]["op"], *S[n-1]["args"]]).strip()
            for n, *_ in BEATS] != expected:
        raise ValueError("The bow lesson changed; review and update the teaser beats")

    times = []
    for step, count, start, end in BEATS:
        i = step - 1
        times.extend(at[i] + lengths[i] * (start + j / (count - 1) * (end - start))
                     for j in range(count))
    times.extend(last + 0.55 + j * 0.08 for j in range(18))
    with TemporaryDirectory() as folder:
        frames = Path(folder)
        for i, time in enumerate(times):
            shot(time).resize((720, 405)).save(frames / f"{i:03}.png")
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(frames / "%03d.png"),
            "-vf", "split[a][b];[a]palettegen=max_colors=160[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
            "-loop", "0", str(args.output),
        ], check=True)


if __name__ == "__main__":
    main()
