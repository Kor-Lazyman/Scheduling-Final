# WAAM Validator Report

## Overall Result

**PASS**

- WAAM Validator version: 1.0.2

## Input Summary

- Directory: `C:\Users\lazzyman\Desktop\REAL_FINAL_CLEAN\requested_trajectories\case_04`
- Trajectory rows: 111321
- Target watertight: True

## Schedule

- Makespan: 28875.93 s
- R1: completion 28871.08 s; Deposition 21666.39 s; Travel 1372.93 s; Wait 5831.75 s
- R2: completion 28875.93 s; Deposition 21522.93 s; Travel 1463.56 s; Wait 5889.45 s
- R3: completion 28496.76 s; Deposition 10617.67 s; Travel 716.97 s; Wait 17162.13 s

## Robot XY Reach

- Passed: True
- R1: max XY distance 1469.68 / 1500.00 mm; XY margin 30.32 mm; violating points 0
- R2: max XY distance 1441.36 / 1500.00 mm; XY margin 58.64 mm; violating points 0
- R3: max XY distance 1352.11 / 1500.00 mm; XY margin 147.89 mm; violating points 0

## Collision

- Arm Envelope events: 0
- Minimum Arm Envelope safety margin: 2.55 mm
- Arm centerline distance at worst case:
  252.55 mm
- Arm required centerline distance at worst case:
  250.00 mm
- TCP_RADIUS events: 0
- Minimum TCP distance: 252.55 mm

## Shape

- Target layer-integrated volume: 6661016.843 mm³
- Deposited volume: 6658775.918 mm³
- Intersection volume: 6658616.276 mm³
- Underfill volume: 2400.421 mm³
- Overfill volume: 159.901 mm³
- Coverage: 99.96%
- Underfill: 0.04%
- Overfill: 0.00%
- IoU: 99.96%
- Failed layers: 0 / 50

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
