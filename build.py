"""Build the Windows GUI executable with the current Python environment."""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distpath", type=Path, default=Path("dist"))
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Build the Windows executable on Windows.")
    root = Path(__file__).resolve().parent
    destination = args.distpath.resolve()
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--onefile", "--windowed", "--name", "CodexRecordFinder",
        "--distpath", str(destination), "--workpath", str(root / "build"),
        "--specpath", str(root / "build"), str(root / "app.py"),
    ], cwd=root, check=True)
    print(f"Built: {destination / 'CodexRecordFinder.exe'}")


if __name__ == "__main__":
    main()
