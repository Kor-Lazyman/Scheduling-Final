"""Plot the selected WAAM trajectory as a per-robot interval Gantt chart."""
from __future__ import annotations

import csv
from pathlib import Path

import plotly.graph_objects as go


COLORS = {"D": "#2563eb", "T": "#f59e0b", "W": "#94a3b8"}
LABELS = {"D": "적층 (D)", "T": "이동 (T)", "W": "대기 (W)"}


def make_gantt(trajectory: Path, case: str, html_file: Path | None = None):
    intervals = {mode: {"start": [], "duration": [], "robot": [], "hover": []}
                 for mode in COLORS}
    makespan = 0.0
    robot_ids = set()

    def add_run(run):
        if run is None:
            return
        rid, mode, start, finish, z = run
        if mode not in intervals or finish <= start:
            return
        data = intervals[mode]
        data["start"].append(start)
        data["duration"].append(finish - start)
        data["robot"].append(f"Robot {rid}")
        data["hover"].append(
            f"{LABELS[mode]}<br>시작 {start:.3f}초 · 종료 {finish:.3f}초"
            f"<br>시작 Z {z:.2f} mm"
        )

    previous, active = None, None
    with trajectory.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            rid = int(row["robot_id"])
            robot_ids.add(rid)
            current_time = float(row["time_s"])
            makespan = max(makespan, current_time)
            if previous is not None and int(previous["robot_id"]) == rid:
                start = float(previous["time_s"])
                mode = previous["mode"]
                if current_time > start and mode in intervals:
                    if active is not None and active[0] == rid and active[1] == mode:
                        active = (rid, mode, active[2], current_time, active[4])
                    else:
                        add_run(active)
                        active = (rid, mode, start, current_time, float(previous["z_mm"]))
            elif previous is not None:
                add_run(active)
                active = None
            previous = row
    add_run(active)

    figure = go.Figure()
    for mode in ("D", "T", "W"):
        data = intervals[mode]
        figure.add_trace(go.Bar(
            name=LABELS[mode], orientation="h", y=data["robot"],
            x=data["duration"], base=data["start"],
            marker_color=COLORS[mode], customdata=data["hover"],
            hovertemplate="%{customdata}<extra></extra>",
        ))
    figure.update_layout(
        title=f"모델 {case} · 로봇 작업 간트차트 · makespan {makespan:.3f}초",
        barmode="overlay", xaxis_title="시간 (초)", yaxis_title="로봇",
        legend_title="구간", height=340, template="plotly_white",
        margin=dict(l=70, r=35, t=65, b=60),
    )
    figure.update_yaxes(categoryorder="array",
                        categoryarray=[f"Robot {rid}" for rid in sorted(robot_ids, reverse=True)])
    figure.add_vline(x=makespan, line_dash="dash", line_color="#dc2626")
    if html_file is not None:
        figure.write_html(html_file, include_plotlyjs="cdn", full_html=True)
    return figure
