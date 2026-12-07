"""Original trajectory plus postprocessing, with per-case fallback limits."""
import argparse
import csv
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASES = tuple(f"{number:02d}" for number in range(1, 7))
MODEL_LIMIT_S = float(os.environ.get("REAL_FINAL_MODEL_LIMIT_S", "280"))
ORIGINAL_SEARCH_DEADLINE_S = 280.0
POSTPROCESS_LIMIT_S = 1800.0
ACTIVE_STAGE = None


def stop_stage(proc):
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True, check=False)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait()


def handle_stop(signum, _frame):
    stop_stage(ACTIVE_STAGE)
    raise SystemExit(128 + signum)


def stage(command, log_path, timeout):
    global ACTIVE_STAGE
    if timeout is not None and timeout <= 0:
        return "TIME_LIMIT", 0.0
    started = time.monotonic()
    with log_path.open("w", encoding="utf-8") as log:
        options = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        proc = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                env=dict(os.environ, PYTHONUTF8="1"), **options)
        ACTIVE_STAGE = proc
        try:
            code = proc.wait(timeout=timeout)
            status = "OK" if code == 0 else f"ERROR_{code}"
        except subprocess.TimeoutExpired:
            stop_stage(proc)
            status = "TIME_LIMIT"
        finally:
            ACTIVE_STAGE = None
    return status, round(time.monotonic() - started, 2)


def report_metrics(report, layer_metrics_path):
    with layer_metrics_path.open(newline="", encoding="utf-8") as file:
        layers = list(csv.DictReader(file))
    return dict(validation=report["status"], makespan_s=report["schedule"]["makespan_s"],
                overall_iou=report["shape"]["iou"],
                min_layer_iou=min(float(row["iou"]) for row in layers),
                collisions=report["collision"]["collision_event_count"])


def metrics(path):
    report = json.loads((path / "validation_result.json").read_text(encoding="utf-8-sig"))
    return report_metrics(report, path / "validation" / "layer_metrics.csv")


def trajectory_makespan(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return max(float(row["time_s"]) for row in csv.DictReader(stream))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, help="directory containing config.yaml and target.stl")
    parser.add_argument("--cases", nargs="+", choices=CASES,
                        help="public model numbers to run (default: 01 02 03 04 05 06)")
    parser.add_argument("--name", default="custom", help="label for a custom experiment")
    parser.add_argument("--unlimited", action="store_true",
                        help="no original planning/total limit; postprocessing stays within 1800 s")
    parser.add_argument("--layer-workers", type=int, default=min(8, os.cpu_count() or 1),
                        help="number of threads for independent layer path generation")
    args = parser.parse_args(argv)
    if args.unlimited and args.input_dir is None:
        parser.error("--unlimited requires --input-dir")
    if args.input_dir is not None and args.cases is not None:
        parser.error("--cases cannot be combined with --input-dir")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.name):
        parser.error("--name must contain only letters, digits, _ or -")
    if args.layer_workers < 1:
        parser.error("--layer-workers must be at least 1")
    if args.input_dir is not None:
        case_dir = args.input_dir.resolve()
        for filename in ("config.yaml", "target.stl"):
            if not (case_dir / filename).is_file():
                parser.error(f"missing {case_dir / filename}")
        jobs = ((args.name, case_dir),)
        prefix = f"custom_{args.name}_"
    else:
        selected_cases = tuple(dict.fromkeys(args.cases or CASES))
        jobs = tuple((case, ROOT / "data" / f"case_{case}") for case in selected_cases)
        prefix = "public_all6_" if selected_cases == CASES else "public_" + "".join(selected_cases) + "_"
    output = ROOT / "results" / (prefix + time.strftime("%Y%m%d_%H%M%S"))
    output.mkdir(parents=True)
    print("OUTPUT", output, flush=True)
    summary = []
    for case, input_dir in jobs:
        started = time.monotonic()
        original = output / f"original_{case}"
        replaced = output / f"replaced_{case}"
        candidates = output / f"collision_skip_{case}"
        row = dict(case=case, limit_s=None if args.unlimited else MODEL_LIMIT_S,
                   original_search_deadline_s=None if args.unlimited else ORIGINAL_SEARCH_DEADLINE_S,
                   postprocess_limit_s=POSTPROCESS_LIMIT_S if args.unlimited else None,
                   layer_workers=args.layer_workers)

        def remaining():
            return max(0.0, MODEL_LIMIT_S - (time.monotonic() - started))

        print("START", case, flush=True)
        status, wall = stage([sys.executable, "-u", "src/solve.py",
                              str(input_dir), str(original),
                              "--deadline", "0" if args.unlimited else "280",
                              "--layer-workers", str(args.layer_workers)],
                             output / f"original_{case}.log",
                             None if args.unlimited else ORIGINAL_SEARCH_DEADLINE_S + 5.0)
        row["original_wall_s"] = wall
        original_stage_status = status
        if not (original / "trajectory.csv").exists():
            row.update(status="ORIGINAL_ERROR", stage_status=status)
        else:
            row["original_makespan_s"] = trajectory_makespan(original / "trajectory.csv")
            row.update(status="ORIGINAL_FALLBACK", selected=str(original),
                       fallback_reason="No valid modified result within the time limit")
            if original_stage_status != "OK":
                row["fallback_reason"] = f"Original planning {original_stage_status}"
            elif not args.unlimited and remaining() <= 0:
                row["fallback_reason"] = f"{MODEL_LIMIT_S:g} s elapsed before postprocessing"
            else:
                post_started = time.monotonic()

                def post_remaining():
                    if args.unlimited:
                        return max(0.0, POSTPROCESS_LIMIT_S - (time.monotonic() - post_started))
                    return remaining()

                status, wall = stage([sys.executable, "-u", "src/replace_long_segments.py",
                                      str(original), str(replaced)],
                                     output / f"replacement_{case}.log", post_remaining())
                row["replacement_wall_s"] = wall
                if status == "OK":
                    status, wall = stage([sys.executable, "-u", "skip_collision_layers.py",
                                          str(original), str(replaced), str(candidates)],
                                         output / f"retime_{case}.log", post_remaining())
                    row["retime_validation_wall_s"] = wall
                    history_path = candidates / "history.json"
                    if status == "OK" and history_path.exists():
                        history = json.loads(history_path.read_text(encoding="utf-8"))
                        final = history[-1]
                        if final["status"] == "PASS" and post_remaining() > 0:
                            selected = Path(final["output"])
                            row.update(status="PASS", selected=str(selected),
                                       skipped_layers=final["skipped_layers"],
                                       **metrics(selected))
                            row.pop("fallback_reason", None)
                        else:
                            row["fallback_reason"] = "No collision-free result within the time limit"
                    else:
                        row["fallback_reason"] = f"Retiming {status}; original restored"
                else:
                    row["fallback_reason"] = f"Replacement {status}; original restored"

            # Validate the original only when a usable edited candidate was not found.
            if row["status"] != "PASS":
                validation_json = output / f"original_validation_{case}.json"
                status, wall = stage([sys.executable, "-m", "waam_validator.cli", "run",
                                      str(original), "--output", str(output / f"original_validation_{case}"),
                                      "--json"], validation_json, None)
                row["original_validation_wall_s"] = wall
                if status != "OK":
                    row.update(status="ORIGINAL_VALIDATION_ERROR", stage_status=status)
                    row.pop("selected", None)
                else:
                    baseline = json.loads(validation_json.read_text(encoding="utf-8-sig"))
                    base_metrics = report_metrics(
                        baseline, output / f"original_validation_{case}" / "layer_metrics.csv")
                    row["original_makespan_s"] = base_metrics["makespan_s"]
                    if baseline["status"] != "PASS":
                        row.update(status="ORIGINAL_VALIDATION_FAIL",
                                   failure_reasons=baseline["failure_reasons"], **base_metrics)
                        row.pop("selected", None)
                    else:
                        row.update(**base_metrics)
        row["total_wall_s"] = round(time.monotonic() - started, 2)
        summary.append(row)
        (output / "comparison.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(row, ensure_ascii=False), flush=True)
    print("ALL_COMPLETE", flush=True)


if __name__ == "__main__":
    if os.name != "nt":
        signal.signal(signal.SIGTERM, handle_stop)
        signal.signal(signal.SIGINT, handle_stop)
    main()
