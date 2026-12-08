#!/usr/bin/env python3
"""Legacy cursor-v6 fixture analysis before independent ripples; not valid for preview/ripple videos."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--assert-valid',action='store_true')
    args=parser.parse_args()
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_streams','-show_frames',
        '-show_entries','stream=width,height:frame=best_effort_timestamp_time','-of','json',str(args.video)]))
    assert (meta['streams'][0]['width'],meta['streams'][0]['height'])==(672,1496)
    # Include the soft blue facets up to the bright rim; keeping the old dark-ink
    # cutoff would crop the idle silhouette and hide its tip from the detector.
    width,height,ox,oy=410,440,150,600
    decoder=subprocess.Popen(['ffmpeg','-v','fatal','-i',str(args.video),'-vf',f'crop={width}:{height}:{ox}:{oy}',
        '-vsync','0','-r','1000000','-f','rawvideo','-pix_fmt','rgb24','pipe:1'],stdout=subprocess.PIPE)
    rows=[]
    try:
        for index,frame in enumerate(meta['frames']):
            data=decoder.stdout.read(width*height*3)
            if len(data)!=width*height*3:raise RuntimeError('Incomplete video frame')
            points=set()
            for i in range(0,len(data),3):
                r,g,b=data[i:i+3]
                if r<150 and g<170 and b<185:points.add(i//3)
            candidates=[]
            while points:
                first=points.pop();stack=[first];component=[]
                while stack:
                    q=stack.pop();component.append(q)
                    for n in (q-width,q+width,q-1,q+1):
                        if n in points and (n//width==q//width or n%width==q%width):points.remove(n);stack.append(n)
                xs=[q%width+ox for q in component];ys=[q//width+oy for q in component]
                box=[min(xs),min(ys),max(xs),max(ys)]
                if 14<=box[2]-box[0]<=40 and 24<=box[3]-box[1]<=50:
                    fraction=(box[0]-236)/(483.84-235.2)
                    error=abs(box[1]-(705+(897.6-703.12)*fraction))
                    if -.03<fraction<1.04 and error<8:
                        # Find the bright rim at the actual tip. The face and its base
                        # deliberately change bounds as the cursor is pressed into 3-D.
                        rim=[]
                        for gy in range(max(oy,box[1]-7),min(oy+height,box[1]+7)):
                            for gx in range(max(ox,box[0]-7),min(ox+width,box[0]+8)):
                                q=((gy-oy)*width+gx-ox)*3;r,g,b=data[q:q+3]
                                if r>100 and g>165 and b>150:rim.append((gx,gy))
                        if not rim:continue
                        top=min(y for x,y in rim);tip_x=statistics.median(x for x,y in rim if y==top)
                        tip=[tip_x,top]
                        error=abs(top-(703.12+(897.6-703.12)*(tip_x-235.2)/(483.84-235.2)))
                        # Soft blue idle facets also have green > red. A larger gap
                        # separates the mint press fill from the idle blue palette.
                        mint=sum(data[q*3+1]-data[q*3]>34 for q in component)
                        candidates.append({'bbox':box,'tip':tip,'pressed':mint>len(component)/2,'path_error_px':error})
            row={'frame':index,'pts_s':float(frame['best_effort_timestamp_time'])}
            if candidates:row.update(min(candidates,key=lambda c:c['path_error_px']))
            rows.append(row)
        if decoder.stdout.read(1):raise RuntimeError('Unexpected extra decoded frames')
    finally:
        decoder.stdout.close();decoder.wait()
    assert decoder.returncode==0
    found=[r for r in rows if 'bbox' in r]
    start=[r for r in found if not r['pressed'] and r['tip'][0]<244]
    end=[r for r in found if not r['pressed'] and r['tip'][0]>478]
    moving=[r for r in found if r['pressed'] and 250<r['tip'][0]<474]
    def drift(group):
        return max((max(r['tip'][axis] for r in group)-min(r['tip'][axis] for r in group) for axis in (0,1)),default=999) if group else 999
    backwards=[(a['frame'],b['frame']) for a,b in zip(moving,moving[1:]) if b['tip'][0]<a['tip'][0]-2]
    metrics={'cursor_frames':len(found),'pressed_frames':sum(r['pressed'] for r in found),
        'pressed_drag_positions':len(set(tuple(r['tip']) for r in moving)),
        'hover_start_drift_px':drift(start),'hover_end_drift_px':drift(end),'drag_backtracks':backwards,
        'hover_start_frames':len(start),'hover_end_frames':len(end),
        'tracked_feature':'bright cursor tip, not animated body/shadow bounds',
        'max_path_error_px':max((r['path_error_px'] for r in moving),default=999)}
    valid=metrics['pressed_drag_positions']>=2 and metrics['hover_start_drift_px']<=2 and metrics['hover_end_drift_px']<=2 and not backwards
    report={'status':'passed' if valid else 'failed','visual_style':'cursor-v6-glow-plane','metrics':metrics,
        'video_sha256':hashlib.sha256(args.video.read_bytes()).hexdigest(),
        'limitation':'Fixture-specific decoded tip analysis; buffer/panel timestamps and frame rate are not measured. Face/base bounds intentionally morph. Press color is visual evidence; actual input state is checked by device tests.',
        'frames':rows}
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='frames'},indent=2))
    if args.assert_valid and not valid:raise SystemExit(1)


if __name__=='__main__':main()
