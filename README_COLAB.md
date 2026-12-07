# REAL_FINAL 실행 코드 (Colab)

이 묶음은 **현재 REAL_FINAL 정식 파이프라인**입니다. 경로 후보 사전계산을 끄는 실험 코드는 포함하지 않습니다.

## Colab에서 실행

1. `REAL_FINAL_RUN.zip`을 Colab의 `/content`에 업로드합니다.
2. Colab 코드 셀에서 다음 명령을 실행합니다.

```python
!unzip -q /content/REAL_FINAL_RUN.zip -d /content
!python /content/REAL_FINAL_RUN/run_real_final_colab.py --zip-results
```

기본 실행은 `data/case_01`부터 `case_06`까지 차례로 계산합니다. 각 모델의 `comparison.json`과 선택된 `trajectory.csv`는 출력된 `results/public_all6_*` 폴더에 저장됩니다. `--zip-results`를 넣으면 결과 ZIP도 생성합니다.

05번만 실행하려면 다음 명령을 사용합니다.

```python
!python /content/REAL_FINAL_RUN/run_real_final_colab.py --cases 05 --zip-results
```

## 새 케이스

`config.yaml`과 `target.stl`을 한 폴더에 넣은 후 실행합니다.

```python
!python /content/REAL_FINAL_RUN/run_real_final_colab.py --custom-dir /content/my_case --name my_case --zip-results
```

새 케이스는 원본 경로 탐색의 시간 제한을 끄고, **선분 치환부터 충돌 재검증까지 합쳐 1,800초**로 제한합니다. 공개 6개 모델은 원본 탐색 마감 280초와 모델별 후처리 포함 280초 예산을 사용합니다. 원본 결과 검증은 회귀 지표 확보를 위해 예산 이후에도 마무리될 수 있습니다.

## 처리 순서

1. STL을 2 mm 층으로 자릅니다.
2. 층별 경로 후보를 여러 스레드로 계산하고, 로봇의 원본 trajectory를 만듭니다. **부채꼴 경계 국소 탐색 단계는 코드에서 제외했습니다.**
3. 각 층의 적층 선분을 일단 모두 `D→T`로 치환한 것으로 가정하고, 긴 선분부터 필요한 만큼 복원합니다. 10개 단위로 범위를 좁힌 뒤 개별 선분까지 확인해 층별·전체 형상 기준을 맞춥니다. 이 단계에서는 Validator를 실행하지 않습니다.
4. 남은 치환의 이동 속도로 시각을 다시 계산한 뒤 Validator로 검증합니다. 충돌이 일어난 층의 치환은 취소하고 재검증합니다.
5. Validator 통과 결과를 선택합니다. 시간 제한이나 검증 실패 시 원본 trajectory를 검증해 회귀합니다.

원본 경로 생성 코드는 [hosukim03/waam-icpbl](https://github.com/hosukim03/waam-icpbl)의 `a0e5371f9daef9ba3fafcd751cbdcf48bd1c3468`을 바탕으로 수정했습니다. 형상 검증기는 [Ha-An/WAAM_Validator](https://github.com/Ha-An/WAAM_Validator)이며, 포함된 검증기 라이선스는 `WAAM_Validator/LICENSE`를 따릅니다.
