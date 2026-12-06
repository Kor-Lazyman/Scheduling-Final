# WAAM Validator Report

## Overall Result

**PASS**

- WAAM Validator version: 1.0.2

## Input Summary

- Directory: `C:\Users\lazzyman\Desktop\REAL_FINAL_CLEAN\requested_trajectories\case_02`
- Trajectory rows: 2969
- Target watertight: True

## Schedule

- Makespan: 1404.73 s
- R1: completion 1369.27 s; Deposition 610.66 s; Travel 131.92 s; Wait 626.69 s
- R2: completion 1352.09 s; Deposition 600.87 s; Travel 145.32 s; Wait 605.90 s
- R3: completion 1404.73 s; Deposition 603.23 s; Travel 89.48 s; Wait 712.02 s

## Robot XY Reach

- Passed: True
- R1: max XY distance 1379.41 / 1500.00 mm; XY margin 120.59 mm; violating points 0
- R2: max XY distance 1388.16 / 1500.00 mm; XY margin 111.84 mm; violating points 0
- R3: max XY distance 1362.25 / 1500.00 mm; XY margin 137.75 mm; violating points 0

## Collision

- Arm Envelope events: 0
- Minimum Arm Envelope safety margin: 5.62 mm
- Arm centerline distance at worst case:
  255.62 mm
- Arm required centerline distance at worst case:
  250.00 mm
- TCP_RADIUS events: 0
- Minimum TCP distance: 255.62 mm

## Shape

- Target layer-integrated volume: 254007.549 mm³
- Deposited volume: 253985.739 mm³
- Intersection volume: 253569.178 mm³
- Underfill volume: 438.382 mm³
- Overfill volume: 416.564 mm³
- Coverage: 99.83%
- Underfill: 0.17%
- Overfill: 0.16%
- IoU: 99.66%
- Failed layers: 0 / 8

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
