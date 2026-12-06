# WAAM Validator Report

## Overall Result

**PASS**

- WAAM Validator version: 1.0.2

## Input Summary

- Directory: `C:\Users\lazzyman\Desktop\REAL_FINAL_CLEAN\requested_trajectories\case_01`
- Trajectory rows: 644
- Target watertight: True

## Schedule

- Makespan: 897.35 s
- R1: completion 897.35 s; Deposition 431.22 s; Travel 57.19 s; Wait 408.94 s
- R2: completion 824.86 s; Deposition 399.60 s; Travel 50.20 s; Wait 375.06 s
- R3: completion 763.43 s; Deposition 0.00 s; Travel 6.18 s; Wait 757.25 s

## Robot XY Reach

- Passed: True
- R1: max XY distance 1457.68 / 1500.00 mm; XY margin 42.32 mm; violating points 0
- R2: max XY distance 1457.55 / 1500.00 mm; XY margin 42.45 mm; violating points 0
- R3: max XY distance 500.00 / 1500.00 mm; XY margin 1000.00 mm; violating points 0

## Collision

- Arm Envelope events: 0
- Minimum Arm Envelope safety margin: 356.06 mm
- Arm centerline distance at worst case:
  606.06 mm
- Arm required centerline distance at worst case:
  250.00 mm
- TCP_RADIUS events: 0
- Minimum TCP distance: 606.06 mm

## Shape

- Target layer-integrated volume: 116840.445 mm³
- Deposited volume: 116086.709 mm³
- Intersection volume: 116018.660 mm³
- Underfill volume: 821.772 mm³
- Overfill volume: 68.049 mm³
- Coverage: 99.30%
- Underfill: 0.70%
- Overfill: 0.06%
- IoU: 99.24%
- Failed layers: 0 / 6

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
