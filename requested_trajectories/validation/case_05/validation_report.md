# WAAM Validator Report

## Overall Result

**PASS**

- WAAM Validator version: 1.0.2

## Input Summary

- Directory: `C:\Users\lazzyman\Desktop\REAL_FINAL_CLEAN\requested_trajectories\case_05`
- Trajectory rows: 408325
- Target watertight: True

## Schedule

- Makespan: 75706.80 s
- R1: completion 75706.80 s; Deposition 75632.47 s; Travel 30.70 s; Wait 43.63 s
- R2: completion 75706.78 s; Deposition 75636.98 s; Travel 29.97 s; Wait 39.83 s
- R3: completion 75706.78 s; Deposition 75644.64 s; Travel 30.26 s; Wait 31.88 s

## Robot XY Reach

- Passed: True
- R1: max XY distance 1296.43 / 1500.00 mm; XY margin 203.57 mm; violating points 0
- R2: max XY distance 1295.11 / 1500.00 mm; XY margin 204.89 mm; violating points 0
- R3: max XY distance 1297.01 / 1500.00 mm; XY margin 202.99 mm; violating points 0

## Collision

- Arm Envelope events: 0
- Minimum Arm Envelope safety margin: 119.38 mm
- Arm centerline distance at worst case:
  369.38 mm
- Arm required centerline distance at worst case:
  250.00 mm
- TCP_RADIUS events: 0
- Minimum TCP distance: 369.38 mm

## Shape

- Target layer-integrated volume: 31086145.215 mm³
- Deposited volume: 31082707.797 mm³
- Intersection volume: 31068368.188 mm³
- Underfill volume: 17778.777 mm³
- Overfill volume: 14339.623 mm³
- Coverage: 99.94%
- Underfill: 0.06%
- Overfill: 0.05%
- IoU: 99.90%
- Failed layers: 0 / 350

## Failure Reasons

None

## Warnings

None

## Validation Violations

These findings contribute to a normal `FAIL`; they do not mean that the pipeline ended with
the fatal status `ERROR`.

None

## Output Files

- `summary.json`
- `validation_report.md`
- `robot_metrics.csv`
- `collision_events.csv`
- `layer_metrics.csv`
- `run.log`
- `validation_inputs.json`

## Interpretation Limitations

본 검증기는 각 로봇을 폭이 고정된 Base–TCP 2D Capsule로 단순화하고, XY 평면상 Capsule 안전 여유와 TCP 허용 원 침범만을 로봇 간 충돌로 판단한다. 검사는 adaptive sample 기반이며 연속시간 swept collision을 보증하지 않는다. 실제 로봇 링크, 관절 자세, Z 방향 분리, 지그 및 환경 충돌은 반영하지 않는다. 형상 검증은 일정한 비드 폭과 layer 높이를 가정한 명목 기하 모델이며 열변형, 비드 형상 변화, 용융풀 거동 및 공정 불안정성을 예측하지 않는다.
