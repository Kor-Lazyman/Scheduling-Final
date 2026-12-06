from pathlib import Path
import json,uuid,zipfile,hashlib
root=Path.cwd();cells=[]
def md(value):cells.append(dict(cell_type='markdown',metadata={},source=value.splitlines(True)))
def code(value):cells.append(dict(cell_type='code',metadata={},execution_count=None,outputs=[],source=value.splitlines(True)))
md('''# REAL_FINAL · 층별 멀티스레드 경로 생성과 후처리
기준: [hosukim03/waam-icpbl main](https://github.com/hosukim03/waam-icpbl/tree/main), 커밋 `a0e5371f9daef9ba3fafcd751cbdcf48bd1c3468`.
원본 `solve.py`가 STL/config로 trajectory.csv를 생성합니다. 이후 각 레이어에서 긴 적층 선분 순서대로 10개씩 묶어 D→T로 치환합니다. 이동 속도로 시각을 다시 계산하며, 충돌한 층은 치환을 건너뛰고 재검증합니다. 추가 툴패스 계획은 하지 않습니다.
각 레이어 IoU는 원본 대비 최대 약 1%p 낮추되 98% 미만은 허용하지 않고, 전체 IoU도 98% 이상 유지합니다.
모델 01~06을 모두 실행합니다. 최초 경로의 **층별 경로 후보 계산**은 여러 스레드에서 동시에 수행하고, 각 층의 결과를 층 번호 순서로 합친 뒤 스케줄링합니다. `LAYER_WORKERS=1`이면 순차 처리입니다. **부채꼴 경계 국소 탐색 단계는 실행 코드에서 제외했습니다.** 원본 경로 탐색의 내부 마감은 280초입니다. 모델별 trajectory 생성부터 후처리까지 누적 280초를 넘으면 후처리를 시작하지 않거나 중단하고 원본 trajectory를 선택합니다. 원본 Validator 결과는 회귀 시에도 표에 사용합니다. 원본 경로 기록과 Validator 실행은 결과 확보를 위해 280초 이후에 마무리될 수 있습니다.''')
code('''from pathlib import Path
import sys,json,zipfile,hashlib,datetime,subprocess
ROOT=Path.cwd()
if not (ROOT/'src/replace_long_segments.py').exists():
    bundle=ROOT/'REAL_FINAL_bundle.zip'
    if not bundle.exists():
        from google.colab import files
        files.upload()
    unpack=ROOT/('real_final_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
    with zipfile.ZipFile(bundle) as archive:
        for item in archive.infolist():
            target=(unpack/item.filename).resolve()
            if not target.is_relative_to(unpack.resolve()):raise ValueError('unsafe ZIP entry')
        archive.extractall(unpack)
    ROOT=unpack/'REAL_FINAL'
manifest=json.loads((ROOT/'bundle_manifest.json').read_text(encoding='utf-8'))
for relative,digest in manifest['sha256'].items():
    assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==digest,relative
print('코드와 입력 확인:',ROOT)''')
md('## 환경 준비')
code('''subprocess.run([sys.executable,'-m','pip','install',str(ROOT/'WAAM_Validator'),'scipy==1.18.1'],check=True)''')
md('## 1~6번 실행·검증')
code('''import os
LAYER_WORKERS=min(8,os.cpu_count() or 1)  # 층별 경로 계산 스레드 수; 필요하면 숫자를 직접 변경
runner=ROOT/'run_realtime_280.py'
proc=subprocess.Popen([sys.executable,'-u',str(runner),
                       '--layer-workers',str(LAYER_WORKERS)],cwd=ROOT,
                      stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
try:
    for line in proc.stdout:print(line,end='',flush=True)
    if proc.wait():raise RuntimeError('실행 로그를 확인하세요')
except BaseException:
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill();proc.wait()
    raise''')
md('## 결과 확인')
code('''folders=sorted((ROOT/'results').glob('public_all6_*'))
output=folders[-1]
rows=json.loads((output/'comparison.json').read_text(encoding='utf-8'))
from IPython.display import display
import pandas as pd
show=pd.DataFrame(rows)
columns=['case','status','original_makespan_s','makespan_s','overall_iou','min_layer_iou','collisions','skipped_layers','original_wall_s','original_validation_wall_s','replacement_wall_s','retime_validation_wall_s','total_wall_s','fallback_reason']
display(show[[column for column in columns if column in show.columns]])
''')
md('## 로봇별 간트차트 · 적층/이동/대기')
code('''sys.path.insert(0,str(ROOT))
from plot_gantt import make_gantt
for row in rows:
    selected=row.get('selected')
    if not selected:
        print(f"모델 {row['case']}: 유효한 trajectory가 없어 간트차트를 생략합니다.")
        continue
    html=output/f"gantt_{row['case']}.html"
    figure=make_gantt(Path(selected)/'trajectory.csv',row['case'],html)
    display(figure)
    print('HTML:',html)
import shutil
archive=Path(shutil.make_archive(str(output),'zip',output))
print('결과 ZIP:',archive)''')
md('''## 새 STL 케이스 실험 (선택 실행)
1. 새 케이스의 `config.yaml`과 `target.stl`을 준비합니다. 두 파일 이름을 그대로 유지하세요.
2. 아래 셀의 `RUN_CUSTOM=True`와 `CUSTOM_NAME`을 설정합니다. Colab에서는 두 파일을 업로드하고, 로컬에서는 출력된 `CUSTOM_DIR` 폴더에 복사합니다.
3. 새 케이스의 원본 경로 탐색은 `--deadline 0`으로 **시간 제한 없이** 실행합니다. 원본 검증 후 **선분 치환 + 시각 재계산 + 충돌 층 재검증의 합계**에만 1,800초(30분) 제한을 적용합니다. 초과하면 원본 trajectory와 원본 검증 지표를 선택합니다.
4. 이 셀을 실행하면 결과 표, 간트차트와 HTML을 만듭니다. 기본 `RUN_CUSTOM=False`이므로 전체 노트북 실행 시 추가 케이스는 자동으로 시작되지 않습니다.''')
code('''RUN_CUSTOM=False
CUSTOM_NAME='my_case'
CUSTOM_DIR=ROOT/'data'/CUSTOM_NAME
print('새 케이스 폴더:',CUSTOM_DIR)
if RUN_CUSTOM:
    from IPython.display import display
    import pandas as pd,shutil
    sys.path.insert(0,str(ROOT))
    from plot_gantt import make_gantt
    CUSTOM_DIR.mkdir(parents=True,exist_ok=True)
    if not all((CUSTOM_DIR/name).is_file() for name in ('config.yaml','target.stl')):
        try:
            from google.colab import files
        except ImportError:
            print('config.yaml 및 target.stl을 위 폴더에 복사한 뒤 다시 실행하세요.')
        else:
            uploaded=files.upload()
            for name,content in uploaded.items():
                if name in ('config.yaml','target.stl'):
                    (CUSTOM_DIR/name).write_bytes(content)
    assert all((CUSTOM_DIR/name).is_file() for name in ('config.yaml','target.stl'))
    custom_workers=min(8,os.cpu_count() or 1)
    command=[sys.executable,'-u',str(ROOT/'run_realtime_280.py'),
             '--input-dir',str(CUSTOM_DIR),'--name',CUSTOM_NAME,'--unlimited',
             '--layer-workers',str(custom_workers)]
    proc=subprocess.Popen(command,cwd=ROOT,stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT,text=True,bufsize=1)
    try:
        for line in proc.stdout: print(line,end='',flush=True)
        if proc.wait(): raise RuntimeError('새 케이스 실행 로그를 확인하세요')
    except BaseException:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill();proc.wait()
        raise
    custom_output=sorted((ROOT/'results').glob(f'custom_{CUSTOM_NAME}_*'))[-1]
    custom_rows=json.loads((custom_output/'comparison.json').read_text(encoding='utf-8'))
    display(pd.DataFrame(custom_rows))
    custom_selected=custom_rows[0].get('selected')
    if custom_selected:
        custom_html=custom_output/f'gantt_{CUSTOM_NAME}.html'
        display(make_gantt(Path(custom_selected)/'trajectory.csv',CUSTOM_NAME,custom_html))
        print('HTML:',custom_html)
    custom_archive=Path(shutil.make_archive(str(custom_output),'zip',custom_output))
    print('결과 ZIP:',custom_archive)''')
for cell in cells:cell['id']=uuid.uuid4().hex[:8]
nb=dict(nbformat=4,nbformat_minor=5,metadata=dict(kernelspec=dict(display_name='Python 3',language='python',name='python3')),cells=cells)
(root/'REAL_FINAL_multithread.ipynb').write_text(json.dumps(nb,ensure_ascii=False,indent=2),encoding='utf-8')
files=list((root/'src').glob('*.py'))+list((root/'WAAM_Validator/src').rglob('*.py'))
files+=[root/'WAAM_Validator'/n for n in ('pyproject.toml','README.md','LICENSE','NOTICE')]
files += [root/name for name in ('run_realtime_280.py','retime_replaced.py','skip_collision_layers.py','plot_gantt.py','REAL_FINAL_multithread.ipynb')]
for case in (f'{number:02d}' for number in range(1,7)):
 files += [root/'data'/f'case_{case}'/n for n in ('config.yaml','target.stl')]
files=[f for f in files if f.is_file()]
manifest=dict(source='https://github.com/hosukim03/waam-icpbl/tree/main',commit='a0e5371f9daef9ba3fafcd751cbdcf48bd1c3468',sha256={f.relative_to(root).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in files})
(root/'bundle_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
with zipfile.ZipFile(root/'REAL_FINAL_bundle.zip','w',zipfile.ZIP_DEFLATED) as archive:
 for f in files+[root/'bundle_manifest.json']:
  archive.write(f,'REAL_FINAL/'+f.relative_to(root).as_posix())
for i,cell in enumerate(cells):
 if cell['cell_type']=='code':compile(''.join(cell['source']),f'cell_{i}','exec')
print('notebook cells',len(cells),'bundle files',len(files))
