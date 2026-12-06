"""Build one offline HTML result page per validated WAAM trajectory."""
from __future__ import annotations

import csv
import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from plot_gantt import make_gantt


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def number(value: object, digits: int = 2) -> str:
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def cell(value: object) -> str:
    return html.escape(str(value))


def render_case(case: str) -> dict[str, object]:
    result_path = ROOT / f"validator_{case}.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    metrics = ROOT / "validation" / f"case_{case}"
    robots = read_csv(metrics / "robot_metrics.csv")
    layers = read_csv(metrics / "layer_metrics.csv")
    status = result.get("status", "UNKNOWN")
    shape = result.get("shape", {})
    collision = result.get("collision", {})
    schedule = result.get("schedule", {})
    figure = make_gantt(ROOT / f"case_{case}" / "trajectory.csv", case)
    gantt = figure.to_html(full_html=False, include_plotlyjs=True, config={"displaylogo": False})

    robot_rows = "".join(
        "<tr>" + "".join(f"<td>{cell(value)}</td>" for value in (
            r.get("robot_id", ""), number(r.get("completion_s")),
            number(r.get("deposition_time_s")), number(r.get("travel_time_s")),
            number(r.get("wait_time_s")), number(r.get("inactive_after_completion_s")),
            number(r.get("deposition_length_mm")), number(r.get("travel_length_mm")),
        )) + "</tr>" for r in robots
    )
    layer_rows = "".join(
        "<tr>" + "".join(f"<td>{cell(value)}</td>" for value in (
            r.get("layer_index", ""), number(r.get("z_bottom_mm")),
            number(r.get("z_top_mm")), number(100 * float(r.get("iou", 0)), 3),
            number(100 * float(r.get("coverage", 0)), 3),
            r.get("passed", ""),
        )) + "</tr>" for r in layers
    )
    layer_plot = "".join(
        f'<div class="layer"><span>{cell(r.get("layer_index", ""))}</span>'
        f'<div class="track"><div class="fill" style="width:{max(0,min(100,float(r.get("iou",0))*100)):.3f}%"></div></div>'
        f'<strong>{number(100*float(r.get("iou",0)), 2)}%</strong></div>'
        for r in layers
    )
    failures = result.get("failure_reasons") or []
    failure_html = ("<section><h2>미통과 사유</h2><ul>" + "".join(f"<li>{cell(x)}</li>" for x in failures) + "</ul></section>") if failures else ""
    page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>WAAM Validator · Case {case}</title><style>
body{{font:15px/1.5 system-ui,'Malgun Gothic',sans-serif;color:#182431;background:#f5f7fa;margin:0}}
main{{max-width:1250px;margin:auto;padding:30px}}h1{{margin:0 0 6px}}h2{{margin:0 0 16px;font-size:20px}}
.lead{{color:#64748b;margin:0 0 24px}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}
.card,section{{background:#fff;border:1px solid #e1e7ee;border-radius:12px;padding:18px;margin-bottom:16px;box-shadow:0 2px 8px #15203108}}
.label{{color:#64748b;font-size:13px}}.value{{font-weight:700;font-size:24px}}.pass{{color:#12805c}}.fail{{color:#bd3030}}
table{{width:100%;border-collapse:collapse;white-space:nowrap}}.scroll{{overflow:auto}}th,td{{text-align:right;border-bottom:1px solid #e5ebf1;padding:8px 10px}}th:first-child,td:first-child{{text-align:left}}th{{background:#f2f5f9}}
.layer{{display:flex;align-items:center;gap:12px;margin:3px 0}}.layer span{{width:36px}}.layer strong{{width:75px;text-align:right;font-size:12px}}
.track{{flex:1;height:12px;border-radius:7px;background:#e7edf4;overflow:hidden}}.fill{{height:100%;background:#2676cc}}
a{{color:#1b63ad}}.links a{{margin-right:18px}}.small{{font-size:12px;color:#64748b}}
</style></head><body><main><h1>WAAM Validator · 모델 {case}</h1><p class="lead">첨부 trajectory.csv를 원본 config.yaml 및 target.stl과 함께 검증한 결과</p>
<div class="grid"><div class="card"><div class="label">검증 상태</div><div class="value {'pass' if status == 'PASS' else 'fail'}">{cell(status)}</div></div>
<div class="card"><div class="label">Makespan</div><div class="value">{number(schedule.get('makespan_s'), 3)} s</div></div>
<div class="card"><div class="label">전체 IoU</div><div class="value">{number(100*float(shape.get('iou') or 0), 3)}%</div></div>
<div class="card"><div class="label">충돌 건수</div><div class="value">{cell(collision.get('collision_event_count', '—'))}</div></div></div>
<section class="links"><a href="../case_{case}/trajectory.csv">입력 trajectory.csv</a><a href="../validation/case_{case}/validation_report.md">Validator 원본 보고서</a><a href="../validator_{case}.json">원본 JSON</a><a href="index.html">전체 목록</a></section>
{failure_html}<section><h2>로봇 동선 · 간트차트</h2>{gantt}</section>
<section><h2>로봇별 시간 및 거리</h2><div class="scroll"><table><thead><tr><th>로봇</th><th>종료 (s)</th><th>적층 (s)</th><th>이동 (s)</th><th>대기 (s)</th><th>종료 후 유휴 (s)</th><th>적층 거리 (mm)</th><th>이동 거리 (mm)</th></tr></thead><tbody>{robot_rows}</tbody></table></div></section>
<section><h2>층별 IoU</h2>{layer_plot}<div class="scroll"><table><thead><tr><th>층</th><th>Z 시작 (mm)</th><th>Z 끝 (mm)</th><th>IoU (%)</th><th>Coverage (%)</th><th>통과</th></tr></thead><tbody>{layer_rows}</tbody></table></div></section>
<p class="small">이 페이지는 WAAM Validator의 JSON 및 CSV 결과를 읽어 만든 정적 HTML입니다. 간트차트는 입력 trajectory.csv에서 생성했습니다.</p></main></body></html>"""
    output = ROOT / "html" / f"case_{case}.html"
    output.parent.mkdir(exist_ok=True)
    output.write_text(page, encoding="utf-8")
    return {"case": case, "status": status, "makespan_s": schedule.get("makespan_s"), "iou": shape.get("iou"), "collision_event_count": collision.get("collision_event_count"), "html": str(output)}


def main() -> None:
    cases = [f"{i:02d}" for i in range(1, 7) if (ROOT / f"validator_{i:02d}.json").exists()]
    summaries = [render_case(case) for case in cases]
    rows = "".join(f'<tr><td><a href="case_{x["case"]}.html">모델 {x["case"]}</a></td><td>{cell(x["status"])}</td><td>{number(x["makespan_s"], 3)}</td><td>{number(100*float(x["iou"] or 0), 3)}%</td><td>{cell(x["collision_event_count"])}</td></tr>' for x in summaries)
    index = f'''<!doctype html><html lang="ko"><meta charset="utf-8"><title>WAAM Validator 결과</title><style>body{{font:16px system-ui,'Malgun Gothic',sans-serif;max-width:900px;margin:50px auto;color:#182431}}table{{width:100%;border-collapse:collapse}}td,th{{padding:12px;border-bottom:1px solid #ddd;text-align:right}}td:first-child,th:first-child{{text-align:left}}a{{color:#1b63ad}}</style><h1>WAAM Validator · 전체 결과</h1><p>각 모델을 클릭하면 독립적인 결과 HTML이 열립니다.</p><table><thead><tr><th>모델</th><th>상태</th><th>Makespan (s)</th><th>IoU</th><th>충돌</th></tr></thead><tbody>{rows}</tbody></table>'''
    (ROOT / "html" / "index.html").write_text(index, encoding="utf-8")
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
