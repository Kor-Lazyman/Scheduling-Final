# -*- coding: utf-8 -*-
"""REAL_FINAL 원본 trajectory 생성기.

1. STL을 층별로 자르고 형상 특징으로 후보 설정을 고른다.
2. 층별 적층 경로 후보를 여러 스레드에서 계산해 재사용한다.
3. 후보 설정을 시험·계획하고 makespan이 가장 짧은 trajectory를 저장한다.

부채꼴 경계를 옮겨 다시 계획하는 국소 탐색은 실행하지 않는다.
계산량(--budget)과 계획 시간(--deadline) 안전장치는 유지한다.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import os
import sys
import time
from pathlib import Path

import numpy as np
import shapely

sys.path.insert(0, str(Path(__file__).parent))

import features  # noqa: E402
import schedule_v8 as s8  # noqa: E402
import toolpath  # noqa: E402
from portfolio import MULTI, PAIR_EPS, PRIORITY, SOLO, TURN, VARIANTS  # noqa: E402

SAMPLE_ALL = 8      # 층이 이 수 이하면 짧게 시험하지 않고 후보를 전부 끝까지 계획한다
SAMPLE = 4          # 그보다 많으면 높이 방향으로 고르게 이만큼의 층으로 짧게 시험해 순서를 정한다
KEEP = 0.10         # 짧은 시험에서 가장 빠른 후보보다 이 비율 넘게 느린 후보는 끝까지 계획하지 않는다
SAMPLE2_FRAC = 0.05  # 남은 후보가 둘 이상이면 2차로 전체 층의 이 비율(최소 SAMPLE2_MIN 층)을 더 시험한다
SAMPLE2_MIN = 8     # (05 는 350층 중 106층에서만 설정 차이가 나서 1차 4층으로는 셋이 똑같이 나왔다)
BUDGET = 320_000    # 계산량 한도(충돌 검사 횟수, 0=한도 없음): 후보 계획과 국소 탐색을 합쳐 이만큼만 쓴다(위 설명)
CHUNK = None        # (--chunk, 시험용) 2·3대 계획의 조각 길이(mm). 원래 길이는 첫 후보 안전장치 길이(--chunk-safe)로 쓴다
# 시간 안전장치(2026-11-29): 코랩에서 형상 하나당 5분(프로그램 시작·파일 쓰기 포함). 이 프로그램이 시작한 뒤 DEADLINE 초
# 안에 계획을 끝낸다. 두 번째 후보부터는 남은 시간으로 짤 수 있는 충돌 검사 횟수(지금까지 잰 1번당 시간 × TIME_SAFETY)
# 안에서만 짜고, 그래도 넘을 것 같으면 멈춘다. 첫 후보는 남은 층을 더 빨리 짜는 설정으로 바꾼다(schedule_v8.TIME_RELAX).
# 국소 탐색은 고른 계획을 다시 짜는 데 든 시간만큼 남아 있을 때만 하고, 넘을 것 같으면 멈추고 다듬기 전 계획을 쓴다.
# 빠른 컴퓨터에서는 마감에 닿지 않아 결과가 그대로다. 이 컴퓨터에서 여러 개를 동시에 돌리는 실험은 --deadline 0 으로 끈다.
DEADLINE = 260.0
TIME_SAFETY = 0.85


def candidates(f: dict) -> list[str]:
    """형상 특징으로 후보 설정을 고른다(portfolio.select_variants 와 같은 규칙)."""
    if f["pair_max"] < PAIR_EPS:
        return list(SOLO if f["reach1"] >= 0.999 else TURN)
    return list(MULTI)


REUSE_DIFF = 0.005  # 아래층과 단면 차이(대칭차 면적 ÷ 면적)가 이보다 작으면 아래층 경로를 다시 써 본다
# 경로 만들 때만 단면 단순화(2026-11-29): 곡면을 잘게 나눈 STL 은 층 단면 꼭짓점이 수천 개라(연습 4 01 평균 8,132개, 19
# 5,045개) 안쪽으로 줄이는 계산(buffer)이 경로 시간의 대부분이다. 꼭짓점이 SIMPLIFY_MIN_VERTS 보다 많은 층만 SIMPLIFY_TOL
# 로 단순화한 단면으로 경로를 고른다(0.05 mm 면 꼭짓점이 절반, 넓이 차이 0.005% 이하. 비드 폭 8 mm 에 비해 아주 작다).
# 층 8개씩 잰 경로 시간: 연습 4 01 −51%, 19 −27%, 연습 3 09 −22%(원래 단면으로 채점해도 모두 목표 통과, 쌓는 시간 ±0.1%).
# 꼭짓점이 2,000개 넘는 형상 21개를 끝까지 풀면 21개 모두 PASS, 경로 시간 −73%(대략), makespan 합계 +0.21% 였지만 형상마다
# 흔들림이 컸다(공개 02 +5.3%, 연습 1 13 +13.6%, 연습 3 17 −5.0%). 경로가 조금만 달라져도 계획이 달라지기 때문이다. 그래서
# 기본으로는 끄고(--simplify 0.05 로 켬), 경로 만들기가 마감에 가까울 때만 쓰는 방법을 따로 정한다.
SIMPLIFY_TOL = 0.0
SIMPLIFY_MIN_VERTS = 2000


def for_paths(A):
    """경로를 고를 단면: 꼭짓점이 많으면 단순화한 단면(올바르지 않거나 비면 원래 단면)."""
    if SIMPLIFY_TOL <= 0 or shapely.get_num_coordinates(A) <= SIMPLIFY_MIN_VERTS:
        return A
    G = A.simplify(SIMPLIFY_TOL, preserve_topology=True)
    return G if (not G.is_empty and G.is_valid) else A


def build_paths(layers: dict, n: int, need: set[str], reuse: bool = False,
                layer_workers: int = 1) -> dict:
    """{'sp': {층: (경로, IoU)}, 'ring': {...}}. toolpath_cache.py 를 코어 하나로 돌린 것과 같다.
    reuse: 아래층과 단면이 거의 같고(REUSE_DIFF) 아래층 경로가 이 층의 형상 목표도 통과하면 그대로 쓴다
    (toolpath_cache 의 --reuse 와 같은 규칙, 점수 재기는 경로 고르기보다 수십 배 싸다).
    경로는 for_paths 단면(꼭짓점이 많으면 단순화)으로 고른다."""
    out = {t: {} for t in need}

    def compute_layer(k: int):
        A = for_paths(layers[k])
        if A.is_empty:
            return k, {}
        got = {}
        if need == {"sp", "ring"}:
            (p1, s1, _), (p2, s2, _) = toolpath.best_paths(A, spiral=True, both=True)
            got["sp"], got["ring"] = (p1, s1["iou"]), (p2, s2["iou"])
        else:
            for t in sorted(need):
                p, sc, _ = toolpath.best_paths(A, spiral=(t == "sp"))
                got[t] = (p, sc["iou"])
        return k, got

    # Without below-layer reuse, each layer depends only on its own section.
    # executor.map returns results in layer order, preserving deterministic caches.
    if not reuse and layer_workers > 1:
        with ThreadPoolExecutor(max_workers=layer_workers) as pool:
            for k, got in pool.map(compute_layer, range(n)):
                for t in need:
                    if t in got:
                        out[t][k] = got[t]
        return out

    prev, prevA = None, None                        # prev = {묶음: 경로}
    for k in range(n):
        A = for_paths(layers[k])
        if A.is_empty:
            continue
        got = {}
        if reuse and prev is not None and A.symmetric_difference(prevA).area / max(A.area, 1e-9) < REUSE_DIFF:
            for t in need:
                sc = toolpath.score(A, prev[t])
                if toolpath.meets(sc):
                    got[t] = (prev[t], sc["iou"])
        todo = need - set(got)
        if todo == {"sp", "ring"}:                  # 두 묶음을 한 번에(고리 후보를 두 번 평가하지 않음)
            (p1, s1, _), (p2, s2, _) = toolpath.best_paths(A, spiral=True, both=True)
            got["sp"], got["ring"] = (p1, s1["iou"]), (p2, s2["iou"])
        else:
            for t in todo:
                p, sc, _ = toolpath.best_paths(A, spiral=(t == "sp"))
                got[t] = (p, sc["iou"])
        for t in need:
            out[t][k] = got[t]
        prev, prevA = {t: got[t][0] for t in need}, A
    return out


def sample_layers(layers: dict, n: int, m: int = SAMPLE, skip: set[int] = frozenset()) -> set[int] | None:
    """짧은 시험에 쓸 층(skip 을 뺀 층에서 높이 방향으로 고르게 m 개). None 이면 전부."""
    ks = [k for k in range(n) if not layers[k].is_empty and k not in skip]
    if not skip and len(ks) <= max(SAMPLE_ALL, m):
        return None
    if len(ks) <= m:
        return set(ks)
    return {ks[i] for i in np.linspace(0, len(ks) - 1, m).round().astype(int)}


def race(names: list[str], trial, layers: dict, n: int, m1: int = SAMPLE) -> tuple[str, dict, list]:
    """(분석용, 쓰지 않음) 후보를 짧게 시험만 해서 하나를 고른다. trial(이름, 층 집합 또는 None) → makespan.
    1차: 고르게 뽑은 m1 층으로 전부 시험, 가장 빠른 것보다 KEEP 넘게 느린 후보는 뺀다.
    2차: 남은 후보가 둘 이상이면 다른 층을 더 시험해 1·2차 합으로 고른다.
    공개 6개 + 연습 1(21개)에서 후보 중 최선보다 +0.56%(7개 형상에서 놓침, 05 +1.14%): 층을 떼어 시험하면
    층이 이어질 때 생기는 차이(앞 층이 끝난 자리에서 다음 층을 시작하는 데서 오는 차이)를 못 본다."""
    rank = {nm: (PRIORITY.index(nm) if nm in PRIORITY else len(PRIORITY), i) for i, nm in enumerate(names)}
    only1 = sample_layers(layers, n, m1)
    total = {nm: trial(nm, only1) for nm in names}
    rounds = [only1]
    if only1 is not None:
        lo = min(total.values())
        keep = [nm for nm in names if total[nm] <= lo * (1 + KEEP)]
        if len(keep) > 1:
            m2 = max(SAMPLE2_MIN, int(np.ceil(SAMPLE2_FRAC * n)))
            only2 = sample_layers(layers, n, m2, skip=only1)
            if only2:
                rounds.append(only2)
                for nm in keep:
                    total[nm] += trial(nm, only2)
        names = keep
    best = min(names, key=lambda nm: (round(total[nm], 6), rank[nm]))
    return best, total, rounds


def best_of_all(names: list[str], trial, plan, layers: dict, n: int, m1: int = SAMPLE):
    """후보를 끝까지 계획해 makespan 이 가장 짧은 것을 고른다(같으면 목록 앞쪽, portfolio.py 와 같은 규칙).
    코어 하나로 차례로 돌리므로 순서가 계산 시간을 좌우한다. 고르게 뽑은 층 m1 개로 짧게 시험해 빨리 끝날
    것 같은 후보부터 계획하고(시험에서 KEEP 넘게 느린 후보는 계획하지 않는다), 앞에서 끝난 후보보다 이미
    느려진 후보는 그 자리에서 멈춘다(가지치기 규칙은 portfolio.py 와 같다: 로봇 시각이 최선을 넘었거나,
    20% 이상 진행해 예상 makespan 이 최선의 1.15배를 넘음).
    trial(이름, 층 집합) → 시험 makespan, plan(이름, bound) → (makespan, 로봇들) 또는 멈췄으면 None.
    돌려주는 값: 고른 이름, (makespan, 로봇들), 시험 값, 끝까지 계획한 후보의 makespan, 시험 층."""
    rank = {nm: i for i, nm in enumerate(names)}
    only1 = sample_layers(layers, n, m1)
    trials = {}
    order = list(names)
    if only1 is not None and len(names) > 1:
        trials = {nm: trial(nm, only1) for nm in names}
        prio = {nm: (PRIORITY.index(nm) if nm in PRIORITY else len(PRIORITY)) for nm in names}
        # 짧은 시험에서 가장 빠른 후보보다 KEEP 넘게 느린 후보는 끝까지 계획하지 않는다
        # (공개 6 + 연습 1(21개)에서 끝까지 계획해 가장 짧았던 후보는 모두 이 안에 있었다)
        lo = min(trials.values())
        order = sorted((nm for nm in names if trials[nm] <= lo * (1 + KEEP)),
                       key=lambda nm: (round(trials[nm], 6), prio[nm], rank[nm]))
    done, best, kept = {}, None, None
    for i, nm in enumerate(order):
        # 첫 후보 안전장치: 아직 끝난 계획이 없는데 마지막 후보면, 계획이 하나는 있어야 하므로 멈추지 않고 끝까지 짠다
        r = plan(nm, None if best is None else done[best], best is None and i == len(order) - 1)
        if r is None:
            continue
        done[nm] = r[0]
        if best is None or (round(r[0], 6), rank[nm]) < (round(done[best], 6), rank[best]):
            best, kept = nm, r               # 로봇 궤적은 지금까지 최선 하나만 들고 있는다
    return best, kept, trials, done, only1


def options(name: str, job: Path, out: Path):
    o = s8.parser().parse_args([str(job), str(out), *VARIANTS[name][1]])
    if CHUNK and o.robots != 1:
        # (--chunk) 2·3대 계획만 조각 길이를 바꾼다(1대는 막힐 일이 거의 없어 그대로). 원래 길이가 더 길면 첫 후보
        # 안전장치 길이로 둔다: 충돌 검사가 남은 몫을 넘을 것 같으면 남은 층은 원래 길이로 짠다
        orig, o.chunk = float(o.chunk), float(CHUNK)
        if orig > o.chunk:
            o.chunk_safe = orig
    return o


def main() -> int:
    global CHUNK, SIMPLIFY_TOL
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("out")
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--reuse", action="store_true", help="거의 같은 아래층의 경로를 다시 쓴다(경로 계산 단축)")
    ap.add_argument("--layer-workers", type=int, default=min(8, os.cpu_count() or 1),
                    help="층별 경로 후보 생성 스레드 수(기본 최대 8, 1=순차 처리; --reuse 시 순차)")
    ap.add_argument("--slow-voronoi", action="store_true", help="중심선 Voronoi 를 예전 방식으로(비교용)")
    ap.add_argument("--sample", type=int, default=SAMPLE, help="짧은 시험에 쓸 층 수")
    ap.add_argument("--variants", default=None, help="후보 설정을 직접 지정(쉼표로 구분). 생략하면 형상 특징으로 고른다")
    ap.add_argument("--budget", type=int, default=BUDGET,
                    help=f"후보 계획의 충돌 검사 횟수 한도(기본 {BUDGET:,}, 0=한도 없음)")
    ap.add_argument("--extra", default=None,
                    help="(실험용) 두 대 이상이 동시에 쌓을 수 있는 형상의 후보 끝에 이 설정들을 더한다(쉼표로 구분)")
    ap.add_argument("--chunk", type=float, default=None,
                    help="(시험용) 2·3대 계획의 조각 길이(mm). 원래 길이(2대 160·3대 220)는 첫 후보 안전장치 길이로 쓴다")
    ap.add_argument("--deadline", type=float, default=DEADLINE,
                    help=f"시간 안전장치: 이 프로그램이 시작한 뒤 이 초 안에 계획을 끝낸다(기본 {DEADLINE:g}, 0=끔. "
                         "이 컴퓨터에서 여러 개를 동시에 돌리는 실험은 0)")
    ap.add_argument("--simplify", type=float, default=SIMPLIFY_TOL,
                    help=f"(시험용) 경로 만들 때 꼭짓점이 {SIMPLIFY_MIN_VERTS:,}개 넘는 단면을 이 길이(mm)로 단순화(기본 0 = 끔)")
    a = ap.parse_args()
    if a.layer_workers < 1:
        ap.error("--layer-workers must be at least 1")
    CHUNK = a.chunk
    SIMPLIFY_TOL = a.simplify
    toolpath.FAST_VORONOI = not a.slow_voronoi
    job, out = Path(a.job).resolve(), Path(a.out).resolve()
    T = {}
    t0 = time.perf_counter()

    pre = s8.prepare(job)
    cfg, n, layers = pre
    s8.apply_config(cfg, False)                     # 비드 폭·속도·형상 목표를 config 로 맞춘다
    T["slice"] = time.perf_counter() - t0

    t = time.perf_counter()
    feat = features.shape_features_from(cfg, n, layers)
    names = [v for v in a.variants.split(",") if v in VARIANTS] if a.variants else candidates(feat)
    if a.extra and not a.variants and names != SOLO:
        names += [v for v in a.extra.split(",") if v in VARIANTS and v not in names]
    T["features"] = time.perf_counter() - t

    t = time.perf_counter()
    caches = build_paths(layers, n, {VARIANTS[nm][2] for nm in names},
                         reuse=a.reuse, layer_workers=a.layer_workers)
    T["paths"] = time.perf_counter() - t

    t = time.perf_counter()

    def trial_run(nm, only):
        return s8.run(job, options(nm, job, out), pre=pre, path_cache=caches[VARIANTS[nm][2]], only=only)[1]

    cost = {}                                       # 후보별로 끝까지 계획하는 데 든 충돌 검사 횟수
    switched = {}                                   # 첫 후보 안전장치로 남은 층을 긴 조각으로 바꾼 층(후보별)
    stopped = {}                                    # 첫 후보 안전장치로 멈추고 다음 후보로 넘어간 까닭(후보별)
    late, relaxed = {}, {}                           # 시간 안전장치: 멈춘 까닭, 첫 후보 설정 바꿈
    dl = t0 + a.deadline if a.deadline > 0 else None   # 시간 안전장치 마감 시각

    def plan(nm, bound, must_finish=False):
        c0 = s8.CHECKS
        tp = time.perf_counter()
        cap = soft = None
        o = options(nm, job, out)
        if a.budget > 0 and cost:
            # 계산량 한도: 첫 후보는 계획이 하나는 있어야 하므로 끝까지 계획하고, 그다음 후보부터는 한도에서
            # 남은 만큼만 계획한다(넘으면 가지치기처럼 멈추고 고르지 않는다)
            cap = a.budget - (c0 - c_plan)
            if cap <= 0:
                return None
        elif a.budget > 0:
            # 첫 후보 안전장치: 끝까지 짜되, 남은 몫을 넘을 것 같으면 남은 층은 그 설정의 --chunk-safe 길이로 짠다.
            # 그래도 크게 넘을 것 같으면 멈추고 다음 후보로 넘어간다(must_finish = 마지막 후보면 끝까지)
            soft = a.budget - (c0 - c_plan)
            if soft <= 0 and not must_finish and getattr(o, "chunk_safe", None):
                stopped[nm] = "남은 몫 없음"
                return None
        if dl is not None and cost:
            # 시간 안전장치(두 번째 후보부터): 남은 시간으로 짤 수 있는 횟수(지금까지 계획에 든 시간 ÷ 충돌 검사 횟수로
            # 1번당 시간을 잼) 안에서만 짠다
            per = (tp - t_plan) / max(c0 - c_plan, 2000)
            cap_t = (dl - tp) / per * TIME_SAFETY
            cap = cap_t if cap is None else min(cap, cap_t)
            if cap <= 0:
                late[nm] = "남은 시간 없음"
                return None
        try:
            robots, mk, *_ = s8.run(job, o, pre=pre, path_cache=caches[VARIANTS[nm][2]],
                                    bound=bound, work_cap=cap, soft_cap=soft, soft_abort=not must_finish,
                                    deadline=dl, time_mode="stop" if cost else "relax")
        except s8.OverBudget as ex:
            stopped[nm] = str(ex)
            return None
        except s8.OverTime as ex:
            late[nm] = str(ex)
            return None
        except s8.Pruned:
            return None
        cost[nm] = s8.CHECKS - c0
        if s8.SWITCHED_AT is not None:
            switched[nm] = s8.SWITCHED_AT
        if s8.TIME_EVENTS:
            relaxed[nm] = list(s8.TIME_EVENTS)
        return mk, robots

    c_plan, t_plan = s8.CHECKS, time.perf_counter()
    best, (mk, robots), trial, full, only = best_of_all(names, trial_run, plan, layers, n, a.sample)
    T["plan"] = time.perf_counter() - t
    used = s8.CHECKS - c_plan                       # 짧은 시험 + 끝까지 계획(멈춘 후보 포함)에 쓴 충돌 검사 횟수
    s8.write(job, out, robots)
    T["total"] = time.perf_counter() - t0

    if a.eval:                                      # 분석용: 멈춘 후보도 끝까지
        for nm in names:
            if nm not in full:
                full[nm] = s8.run(job, options(nm, job, out), pre=pre, path_cache=caches[VARIANTS[nm][2]])[1]

    # 후보별: 이름, 짧은 시험 makespan, 끝까지 계획한 makespan(가지치기로 멈춘 후보는 빈칸, --eval 이면 채움)
    lines = [f"features\t{' '.join(f'{k}={v:.3g}' for k, v in feat.items())}",
             "sample\t" + ("all" if only is None else ",".join(map(str, sorted(only))))]
    for nm in names:
        tr = f"{trial[nm]:.3f}" if nm in trial else ""
        fu = f"{full[nm]:.3f}" if nm in full else ""
        lines.append(f"{nm}\t{tr}\t{fu}")
    lines.append(f"best\t{best}")
    if CHUNK:
        lines.append(f"chunk\t{CHUNK:g}")              # (--chunk) 2·3대 계획의 조각 길이
    for nm, k in switched.items():
        lines.append(f"safe\t{nm} layer={k}")       # 첫 후보 안전장치: 이 층부터 긴 조각으로 짰다
    for nm, why in stopped.items():
        lines.append(f"safe\t{nm} stop {why}")      # 첫 후보 안전장치: 긴 조각으로도 크게 넘을 것 같아 멈춤
    for nm, evs in relaxed.items():                 # 시간 안전장치: 첫 후보의 남은 층을 더 빨리 짜는 설정으로
        for k, what in evs:
            lines.append(f"deadline\t{nm} layer={k} {what}")
    for nm, why in late.items():                    # 시간 안전장치: 두 번째 후보부터 멈춤
        lines.append(f"deadline\t{nm} stop {why}")
    lines.append(f"checks\tplan={used} total={used}")
    lines.append("time\t" + " ".join(f"{k}={v:.1f}s" for k, v in T.items()))
    (out / "solve.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{job.name}: 후보 {len(names)}개 → {best} makespan={mk:.1f}s 계산 {T['total']:.1f}s "
          f"(자르기 {T['slice']:.1f} 특징 {T['features']:.1f} 경로 {T['paths']:.1f} 시험·계획 {T['plan']:.1f})"
          + f" 충돌 검사 {used:,}번"
          + "".join(f" (안전장치: {nm} 층 {k}부터 긴 조각)" for nm, k in switched.items())
          + "".join(f" (안전장치: {nm} 멈춤)" for nm in stopped)
          + "".join(f" (시간 안전장치: {nm} {len(evs)}단계까지 빠르게)" for nm, evs in relaxed.items())
          + "".join(f" (시간 안전장치: {nm} 멈춤)" for nm in late),
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
