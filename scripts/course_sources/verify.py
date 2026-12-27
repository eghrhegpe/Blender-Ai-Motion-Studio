"""Run the course checks in an isolated Blender process."""
from pathlib import Path
import subprocess


def run_blender_checks(page: Path, executable: str) -> None:
    script = Path(__file__).resolve().with_name('blender_checks.py')
    subprocess.run([
        executable, '--background', '--factory-startup', '--python-exit-code', '1',
        '--python', str(script), '--', str(page.resolve()),
    ], check=True)
