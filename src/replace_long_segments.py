"""Convert long deposition intervals to nondeposition travel after original solve.py.

Candidates are evaluated in each layer in deterministic batches of ten, longest first.
The original XYZ and timestamps remain unchanged; only D becomes T.
"""
from __future__ import annotations
import argparse,csv,json,shutil,subprocess,sys
from pathlib import Path
import numpy as np
from shapely import LineString,union_all
from shapely.geometry import Polygon
from waam_validator.config.loader import load_config
from waam_validator.trajectory.loader import load_trajectory_csv
from waam_validator.shape.target import load_target_mesh,slice_target_layers
from waam_validator.shape.layer_index import determine_layer_index
from waam_validator.shape.deposition import build_deposited_layers
from waam_validator.shape.polygon_utils import normalize_polygon
from waam_validator.shape.metrics import compute_shape_metrics

BATCH_SIZE=10
MIN_IOU=0.98
TARGET_LOSS_PP=1.0


def write_modified(source,destination,selected):
    with source.open(newline='',encoding='utf-8') as f:
        reader=csv.DictReader(f);rows=list(reader);names=reader.fieldnames
    counters={}
    for row in rows:
        rid=int(row['robot_id']);index=counters.get(rid,0);counters[rid]=index+1
        if (rid,index) in selected:
            assert row['mode']=='D'
            row['mode']='T'
    with destination.open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=names);writer.writeheader();writer.writerows(rows)


def optimize(source,output):
    output.mkdir(parents=True,exist_ok=False)
    for name in ('config.yaml','target.stl'):shutil.copy2(source/name,output/name)
    config=load_config(source/'config.yaml');original=load_trajectory_csv(source/'trajectory.csv',config)
    mesh=load_target_mesh(source/'target.stl',config)
    deposited=build_deposited_layers(original,config)
    targets=slice_target_layers(mesh,sorted(deposited),config)
    baseline,base_layers=compute_shape_metrics(deposited,targets,config)
    floor=max(MIN_IOU,config.shape_validation.minimum_overall_iou)
    layer_floor=max(MIN_IOU,config.shape_validation.minimum_layer_iou)
    goal=max(floor,baseline.iou-TARGET_LOSS_PP/100)
    radius=config.process.bead_width_mm/2
    shape=config.shape_validation
    beads={layer:[] for layer in targets};candidates=[]
    for robot in original.robots:
        rid=int(robot.robot_id)
        for index,mode in enumerate(robot.mode[:-1]):
            if int(mode)!=1:continue
            a,b=robot.xyz_mm[index],robot.xyz_mm[index+1]
            length=float(np.linalg.norm(b[:2]-a[:2]))
            layer=determine_layer_index(float((a[2]+b[2])/2),config)
            geometry=LineString([a[:2],b[:2]]).buffer(radius,
                quad_segs=shape.polygon_buffer_resolution,cap_style='round',join_style='round')
            beads[layer].append(((rid,index),geometry))
            if length>=0.01:candidates.append((length,rid,index,layer))
    candidates_by_layer={layer:[] for layer in targets}
    for item in candidates:candidates_by_layer[item[3]].append(item)
    for layer in candidates_by_layer:
        candidates_by_layer[layer].sort(key=lambda item:(-item[0],item[1],item[2]))
    totals=np.array([sum(x.target_area_mm2 for x in base_layers),
                     sum(x.deposited_area_mm2 for x in base_layers),
                     sum(x.intersection_area_mm2 for x in base_layers)],dtype=float)
    by_layer={int(x.layer_index):np.array([x.target_area_mm2,x.deposited_area_mm2,
                                          x.intersection_area_mm2],dtype=float) for x in base_layers}
    original_layer_ious={int(x.layer_index):float(x.iou) for x in base_layers}
    layer_goals={layer:max(layer_floor,iou-0.01) for layer,iou in original_layer_ious.items()}
    selected=set();accepted=[];batch_records=[]
    for layer in sorted(candidates_by_layer):
        local=candidates_by_layer[layer]
        for offset in range(0,len(local),BATCH_SIZE):
            batch=local[offset:offset+BATCH_SIZE]
            proposed=selected|{(rid,index) for _,rid,index,_ in batch}
            remaining=[geometry for key,geometry in beads[layer] if key not in proposed]
            geometry=normalize_polygon(union_all(remaining) if remaining else Polygon(),
                shape.polygon_snap_tolerance_mm,shape.area_epsilon_mm2)
            target=targets[layer];intersection=float(target.intersection(geometry).area)
            area=np.array([float(target.area),float(geometry.area),intersection])
            denominator=area[0]+area[1]-area[2]
            layer_iou=intersection/denominator if denominator else 0.
            trial=totals+area-by_layer[layer]
            target_area,printed_area,inter=trial
            union=target_area+printed_area-inter
            overall=inter/union if union else 0.
            coverage=inter/target_area if target_area else 0.
            overfill=(printed_area-inter)/target_area if target_area else 0.
            passes=bool(layer_iou>=layer_goals[layer] and overall>=floor
                and coverage>=config.shape_validation.minimum_overall_coverage
                and overfill<=config.shape_validation.maximum_overall_overfill_ratio)
            batch_records.append(dict(layer=layer,first_rank_in_layer=offset+1,
                count=len(batch),accepted=passes,layer_iou_if_accepted=layer_iou,
                overall_iou_if_accepted=overall))
            if passes:
                selected=proposed;totals=trial;by_layer[layer]=area;deposited[layer]=geometry
                accepted+=batch
            if offset%100==0:print('layer',layer,'batch',offset//BATCH_SIZE+1,
                                   'accepted segments',len(accepted),flush=True)
            if passes and layer_iou-layer_goals[layer]<=0.0005:break
    write_modified(source/'trajectory.csv',output/'trajectory.csv',selected)
    def validate():
        with (output/'validation_result.json').open('w',encoding='utf-8') as f:
            subprocess.run([sys.executable,'-m','waam_validator.cli','run',str(output),
                            '--output',str(output/'validation'),'--json'],stdout=f,stderr=subprocess.STDOUT)
        return json.loads((output/'validation_result.json').read_text(encoding='utf-8-sig'))
    result=validate()
    if result['status']!='PASS':
        # Original generated trajectory is known to be the safe fallback.
        shutil.copy2(source/'trajectory.csv',output/'trajectory.csv')
        restored=len(selected);result=validate()
    else:restored=0
    audit=dict(source=str(source),batch_size=BATCH_SIZE,order='longest_first',
        baseline_iou=baseline.iou,minimum_iou=floor,layer_goals=layer_goals,
        attempted_batches=len(batch_records),accepted_segments=len(accepted),
        restored_segments=restored,accepted_length_mm=sum(x[0] for x in accepted),
        batches=batch_records,final_status=result['status'],final_iou=result['shape']['iou'])
    (output/'replacement_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ('accepted_segments','restored_segments','final_status','final_iou')}),flush=True)
    return audit


def main():
    ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);ap.add_argument('output',type=Path)
    args=ap.parse_args();optimize(args.source.resolve(),args.output.resolve())
if __name__=='__main__':main()
