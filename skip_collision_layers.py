"""Skip D-to-T substitutions in layers where retimed robots collide."""
import argparse
import csv
import json
from bisect import bisect_right
from pathlib import Path

import yaml

from retime_replaced import run


def collision_layers(output: Path, changed_by_layer: dict) -> set[int]:
    config = yaml.safe_load((output / "config.yaml").read_text(encoding="utf-8"))
    process = config["process"]
    height = float(process["layer_height_mm"])
    base = float(process["build_plane_z_mm"])
    with (output / "trajectory.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    robots = {}
    for row in rows:
        robots.setdefault(int(row["robot_id"]), []).append(row)
    times = {rid: [float(row["time_s"]) for row in rr] for rid, rr in robots.items()}
    layers = set()
    with (output / "validation" / "collision_events.csv").open(newline="", encoding="utf-8") as f:
        for event in csv.DictReader(f):
            t = float(event["minimum_distance_time_s"])
            for field in ("robot_a", "robot_b"):
                rid = int(event[field])
                idx = max(0, min(len(robots[rid]) - 2, bisect_right(times[rid], t) - 1))
                row = robots[rid][idx]
                z = float(row["z_mm"])
                layer = round((z - base) / height - 0.5)
                if changed_by_layer.get(layer, 0):
                    layers.add(layer)
    return layers


def main(source: Path, replaced: Path, output_root: Path):
    skipped = set()
    history = []
    for attempt in range(20):
        out = output_root / f"attempt_{attempt:02d}"
        result = run(source, replaced, out, skipped)
        result["output"] = str(out)
        history.append(result)
        print(json.dumps({k: result[k] for k in
                          ("status", "retimed_makespan_s", "skipped_layers", "output")}), flush=True)
        if result["status"] == "PASS":
            break
        implicated = collision_layers(out, result["changed_by_layer"])
        new = implicated - skipped
        if not new:
            remaining = set(result["changed_by_layer"]) - skipped
            if not remaining:
                break
            # A collision can be caused by an earlier layer's accumulated time shift.
            new = {min(remaining)}
        skipped |= new
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("source", "replaced", "output_root"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    main(args.source, args.replaced, args.output_root)
