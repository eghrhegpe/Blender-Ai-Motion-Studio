"""Run the course checks in an isolated Blender process."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def run_blender_checks(page: Path, executable: str) -> None:
    script = Path(__file__).resolve().with_name('blender_checks.py')
    # A launcher can exit successfully without ever running our Python script.
    with TemporaryDirectory() as folder:
        receipt = Path(folder).resolve() / 'result'
        env = dict(os.environ, MOTION_STUDIO_CHECK_RECEIPT=str(receipt))
        subprocess.run([
            executable, '--background', '--factory-startup', '--python-exit-code', '1',
            '--python', str(script), '--', str(page.resolve()),
        ], check=True, timeout=120, env=env)
        if not receipt.is_file() or receipt.read_bytes() != b'ok':
            raise ValueError('Blender exited without confirming completion of the course checks.')
