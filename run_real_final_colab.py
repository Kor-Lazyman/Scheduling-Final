"""Run the REAL_FINAL pipeline from a Colab terminal without a notebook."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def install_if_needed():
    if all(importlib.util.find_spec(name) is not None for name in ("waam_validator", "scipy")):
        return
    subprocess.run([sys.executable, "-m", "pip", "install",
                    str(ROOT / "WAAM_Validator"), "scipy==1.18.1"], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1),
                        help="threads for independent layer path generation")
    parser.add_argument("--cases", nargs="+", choices=tuple(f"{n:02d}" for n in range(1, 7)),
                        help="run only these public models, e.g. --cases 05")
    parser.add_argument("--custom-dir", type=Path,
                        help="optional new case directory with config.yaml and target.stl")
    parser.add_argument("--name", default="custom", help="label for --custom-dir")
    parser.add_argument("--zip-results", action="store_true")
    args = parser.parse_args()
    install_if_needed()
    command = [sys.executable, "-u", str(ROOT / "run_realtime_280.py"),
               "--layer-workers", str(args.workers)]
    if args.custom_dir is not None:
        command += ["--input-dir", str(args.custom_dir.resolve()),
                    "--name", args.name, "--unlimited"]
    elif args.cases is not None:
        command += ["--cases", *args.cases]
    output = None
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, bufsize=1)
    try:
        for line in process.stdout:
            print(line, end="", flush=True)
            if line.startswith("OUTPUT "):
                output = Path(line[7:].strip())
        if process.wait():
            raise RuntimeError(f"REAL_FINAL exited with code {process.returncode}")
    except BaseException:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        raise
    if output is None:
        raise RuntimeError("Result directory was not reported")
    rows = json.loads((output / "comparison.json").read_text(encoding="utf-8"))
    print("\ncase | status | makespan_s | IoU | compute_s")
    for row in rows:
        print(f"{row['case']} | {row['status']} | "
              f"{row.get('makespan_s', '—')} | "
              f"{row.get('overall_iou', '—')} | "
              f"{row.get('total_wall_s', '—')}")
    if args.zip_results:
        archive = shutil.make_archive(str(output), "zip", output)
        print("Result archive:", archive)


if __name__ == "__main__":
    main()
