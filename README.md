# Scheduling-Final

WAAM 다중 로봇 적층 경로를 생성하고 WAAM Validator로 검증하는 실행 묶음입니다.

## 시작하기

| 파일 | 용도 |
| --- | --- |
| `Run Heuristic.ipynb` | 공개 모델 01~06에 대해 휴리스틱 경로 생성과 검증 실행 |
| `Run Other cases.ipynb` | 새 `config.yaml`·`target.stl` 케이스 실행 |
| `Run_in_colab.ipynb` | 제공된 멀티스레드 Colab 노트북 전체 워크플로 |

Colab에서 노트북을 열 때 이 저장소를 `/content/Scheduling-Final`에 복제한 뒤 첫 셀부터 실행합니다. CLI는 `python run_real_final_colab.py --zip-results`이며, 상세 설명은 [README_COLAB.md](README_COLAB.md)에 있습니다.

`requested_trajectories/html/index.html`은 제공받은 6개 trajectory를 WAAM Validator로 검증한 정적 결과 목록입니다. 개별 HTML에서 간트차트, 로봇별 시간, 층별 IoU를 확인할 수 있습니다. 검증 입력과 원본 JSON·CSV도 같은 폴더에 보관했습니다.

후처리는 각 층의 적층 선분을 먼저 모두 생략하고, 긴 선분부터 복원해 형상 기준을 충족합니다. 복원된 후보의 시간을 다시 계산한 후 Validator를 실행하며, 실패하거나 시간 한도를 넘으면 원본을 검증해 사용합니다.

기반 코드: [waam-icpbl](https://github.com/hosukim03/waam-icpbl), 검증기: [WAAM_Validator](https://github.com/Ha-An/WAAM_Validator). 검증기 라이선스는 `WAAM_Validator/LICENSE`를 따릅니다.
