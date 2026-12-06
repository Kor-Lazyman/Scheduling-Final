"""Recompute timestamps after D-to-T replacement; retain robot path and waits."""
import argparse
import csv
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml


def run(source: Path, replaced: Path, output: Path, skip_layers=()) -> dict:
    output.mkdir(parents=True, exist_ok=False)
    for name in ("config.yaml", "target.stl"):
        shutil.copy2(replaced / name, output / name)
    with (source / "trajectory.csv").open(newline="", encoding="utf-8") as f:
        original = list(csv.DictReader(f))
    with (replaced / "trajectory.csv").open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = reader.fieldnames
    assert len(original) == len(rows)
    config = yaml.safe_load((replaced / "config.yaml").read_text(encoding="utf-8"))
    speed = float(config["process"]["travel_speed_mm_s"])
    process = config["process"]
    layer_height = float(process["layer_height_mm"])
    build_z = float(process["build_plane_z_mm"])
    by_robot = {}
    for a, b in zip(original, rows):
        assert all(a[k] == b[k] for k in fields if k != "mode")
        by_robot.setdefault(b["robot_id"], []).append((a, b))
    skipped = set(skip_layers)
    changed_by_layer = {}
    for pair_rows in by_robot.values():
        for (a, b), (next_a, _) in zip(pair_rows, pair_rows[1:]):
            if a["mode"] == "D" and b["mode"] == "T":
                z = (float(a["z_mm"]) + float(next_a["z_mm"])) / 2
                layer = round((z - build_z) / layer_height - 0.5)
                changed_by_layer[layer] = changed_by_layer.get(layer, 0) + 1
                if layer in skipped:
                    b["mode"] = "D"
    saved = {}
    for rid, pair_rows in by_robot.items():
        now = float(pair_rows[0][0]["time_s"])
        pair_rows[0][1]["time_s"] = f"{now:.6f}"
        for (a, b), (next_a, next_b) in zip(pair_rows, pair_rows[1:]):
            old_duration = float(next_a["time_s"]) - float(a["time_s"])
            if a["mode"] == "D" and b["mode"] == "T":
                length = math.dist(
                    [float(a[k]) for k in ("x_mm", "y_mm", "z_mm")],
                    [float(next_a[k]) for k in ("x_mm", "y_mm", "z_mm")],
                )
                full_speed_duration = length / speed + (2e-6 if length < 1 else 0)
                duration = full_speed_duration
            else:
                duration = old_duration
            now += duration
            next_b["time_s"] = f"{now:.6f}"
        saved[rid] = float(pair_rows[-1][0]["time_s"]) - now
    with (output / "trajectory.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    validation_file = output / "validation_result.json"
    with validation_file.open("w", encoding="utf-8") as f:
        env = dict(os.environ)
        validator_src = str(Path(__file__).resolve().parent / "WAAM_Validator" / "src")
        env["PYTHONPATH"] = validator_src + os.pathsep + env.get("PYTHONPATH", "")
        subprocess.run(
            [sys.executable, "-m", "waam_validator.cli", "run", str(output),
             "--output", str(output / "validation"), "--json"],
            stdout=f, stderr=subprocess.STDOUT, check=False, env=env,
        )
    result = json.loads(validation_file.read_text(encoding="utf-8-sig"))
    summary = {
        "status": result["status"],
        "skipped_layers": sorted(skipped),
        "changed_by_layer": changed_by_layer,
        "original_makespan_s": max(float(x["time_s"]) for x in original),
        "retimed_makespan_s": max(float(x["time_s"]) for x in rows),
        "robot_time_saved_s": saved,
        "failure_reasons": result.get("failure_reasons", []),
        "issues": result.get("issues", []),
    }
    (output / "retime_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("replaced", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--skip-layer", type=int, action="append", default=[])
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.replaced, args.output, args.skip_layer)))
