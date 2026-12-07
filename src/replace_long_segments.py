"""Remove eligible deposition segments, then restore the longest until shape limits hold.

This stage only estimates shape. The final retimed trajectory is validated later.
The original XYZ and timestamps remain unchanged; only D becomes T.
"""
from __future__ import annotations
import argparse,csv,json,shutil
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
        # Long beads recover the most area per restored segment.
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
        if not local:
            continue
        keys=[(rid,index) for _,rid,index,_ in local]
        geometry_by_key=dict(beads[layer])
        fixed=[geometry for key,geometry in beads[layer] if key not in set(keys)]

        def evaluate(restored_count):
            # Every candidate starts removed. Restore the longest prefix.
            remaining=fixed+[geometry_by_key[key] for key in keys[:restored_count]]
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
            passes=bool(layer_iou>=layer_goals[layer] and overall>=goal
                and coverage>=config.shape_validation.minimum_overall_coverage
                and overfill<=config.shape_validation.maximum_overall_overfill_ratio)
            batch_records.append(dict(layer=layer,restored=restored_count,
                removed=len(local)-restored_count,passes=passes,
                layer_iou=layer_iou,overall_iou=overall))
            return passes,area,geometry

        # Binary search in ten-segment blocks, then refine the boundary.
        blocks=(len(local)+BATCH_SIZE-1)//BATCH_SIZE
        low,high=0,blocks
        while low<high:
            mid=(low+high)//2
            if evaluate(min(len(local),mid*BATCH_SIZE))[0]:
                high=mid
            else:
                low=mid+1
        block_count=min(len(local),low*BATCH_SIZE)
        if not evaluate(block_count)[0]:
            raise ValueError(f'Layer {layer}: even the original shape misses the requested limits')
        low=max(0,block_count-BATCH_SIZE+1);high=block_count
        while low<high:
            mid=(low+high)//2
            if evaluate(mid)[0]: high=mid
            else: low=mid+1
        restored=low
        passes,area,geometry=evaluate(restored)
        if not passes:
            raise ValueError(f'Layer {layer}: restoration failed')
        removed_keys=set(keys[restored:])
        selected.update(removed_keys)
        accepted.extend(local[restored:])
        totals=totals+area-by_layer[layer]
        by_layer[layer]=area
        deposited[layer]=geometry
        print('layer',layer,'removed',len(removed_keys),'restored',restored,
              'of',len(local),'candidates',flush=True)
    write_modified(source/'trajectory.csv',output/'trajectory.csv',selected)
    union=totals[0]+totals[1]-totals[2]
    estimated_iou=float(totals[2]/union) if union else 0.
    audit=dict(source=str(source),batch_size=BATCH_SIZE,order='restore_longest_first',
        strategy='remove_all_then_restore',baseline_iou=baseline.iou,
        minimum_iou=goal,layer_goals=layer_goals,
        shape_evaluations=len(batch_records),candidate_segments=len(candidates),
        accepted_segments=len(accepted),restored_segments=len(candidates)-len(accepted),
        accepted_length_mm=sum(x[0] for x in accepted),
        batches=batch_records,estimated_iou=estimated_iou)
    (output/'replacement_audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    print(json.dumps({k:audit[k] for k in ('accepted_segments','restored_segments','estimated_iou')}),flush=True)
    return audit


def main():
    ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);ap.add_argument('output',type=Path)
    args=ap.parse_args();optimize(args.source.resolve(),args.output.resolve())
if __name__=='__main__':main()
