"""Official split-aware AndroidControl TFRecord inspection and next-action export."""

import sys as _gpu_sys, pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/"scripts"))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,json,os,pathlib
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2')
os.environ.setdefault('TF_NUM_INTEROP_THREADS','2');os.environ.setdefault('TF_NUM_INTRAOP_THREADS','2')
import tensorflow as tf
from android_env.proto.a11y import android_accessibility_forest_pb2
from google.protobuf.json_format import MessageToDict
from matrix_images import png_dimensions

ROOT=pathlib.Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'config/gui-benchmarks.json').read_text())
DATA=pathlib.Path(CONFIG['dataset_cache'])

def records(split,limit=None,require_all_shards=False):
    split_map=json.loads((DATA/'splits.json').read_text())
    selected=set(map(int,split_map[split])) if split!='all' else None
    paths=sorted(str(p) for p in DATA.glob('android_control-*-of-00020') if pathlib.Path(str(p)+'.verified.json').exists())
    if not paths:raise RuntimeError('No verified complete shards; run scripts/download-androidcontrol.py')
    if require_all_shards and {pathlib.Path(p).name for p in paths}!={f'android_control-{i:05d}-of-00020' for i in range(20)}:raise RuntimeError('Full evaluation requires all 20 verified shards')
    dataset=tf.data.TFRecordDataset(paths,compression_type='GZIP',num_parallel_reads=1)
    options=tf.data.Options();options.threading.private_threadpool_size=2;dataset=dataset.with_options(options)
    emitted=0
    for record in dataset:
        example=tf.train.Example.FromString(record.numpy());fields=example.features.feature
        episode_id=int(fields['episode_id'].int64_list.value[0])
        if selected is not None and episode_id not in selected:continue
        yield episode_id,fields
        emitted+=1
        if limit is not None and emitted>=limit:return

def decoded_steps(episode_id,fields,level):
    text=lambda key:[x.decode('utf-8') for x in fields[key].bytes_list.value]
    goal=text('goal')[0];actions=[json.loads(x) for x in text('actions')]
    instructions=text('step_instructions');screens=fields['screenshots'].bytes_list.value;trees=fields['accessibility_trees'].bytes_list.value
    widths=fields['screenshot_widths'].int64_list.value;heights=fields['screenshot_heights'].int64_list.value
    if (len(actions)!=len(screens)-1 or len(instructions)!=len(actions)
            or len(trees)!=len(screens) or len(widths)!=len(screens) or len(heights)!=len(screens)):
        raise RuntimeError('Unexpected official episode alignment')
    for step,action in enumerate(actions):
        forest=android_accessibility_forest_pb2.AndroidAccessibilityForest.FromString(trees[step])
        # Official metadata can retain portrait dimensions after rotation.
        # Pixels and accessibility bounds already share the rotated coordinate space.
        width,height=png_dimensions(screens[step])
        yield {'episode_id':episode_id,'step':step,'instruction_level':level,'instruction':goal if level=='high' else instructions[step],
               'history_source':'ground_truth_teacher_forced','previous_actions':actions[:step],
               'screen_width':width,'screen_height':height,
               'recorded_screen_width':int(widths[step]),'recorded_screen_height':int(heights[step]),
               'accessibility_forest':MessageToDict(forest,preserving_proto_field_name=True),
               'expected_action':action},screens[step]

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['inspect','export'])
    parser.add_argument('--split',choices=['train','validation','test','all'],default='test');parser.add_argument('--episodes',type=int,default=5)
    parser.add_argument('--instruction-level',choices=['high','low'],default='high');parser.add_argument('--output',type=pathlib.Path)
    args=parser.parse_args()
    if args.episodes<1:parser.error('--episodes must be positive')
    action_counts=collections.Counter();ids=[];steps=0;shape=None
    if args.output:args.output.parent.mkdir(parents=True,exist_ok=True)
    stream=args.output.open('w') if args.command=='export' and args.output else None
    labels=args.output.with_suffix('.labels.jsonl').open('w') if stream else None
    if args.command=='export' and stream is None:parser.error('export requires --output')
    try:
        for episode_id,fields in records(args.split,args.episodes):
            ids.append(episode_id)
            for row,png in decoded_steps(episode_id,fields,args.instruction_level):
                if shape is None:
                    image=tf.io.decode_png(png,channels=3);shape=list(image.shape)
                    if shape[:2]!=[row['screen_height'],row['screen_width']]:raise RuntimeError('Screenshot and recorded dimensions differ')
                steps+=1;action_counts[row['expected_action']['action_type']]+=1
                if stream:
                    image_path=args.output.parent/(args.output.stem+'.screenshots')/str(episode_id)/f'{row["step"]:03d}.png'
                    image_path.parent.mkdir(parents=True,exist_ok=True)
                    image_path.write_bytes(png)
                    row['screenshot_path']=str(image_path.relative_to(args.output.parent))
                    reference=row.pop('expected_action')
                    labels.write(json.dumps({'episode_id':episode_id,'step':row['step'],'expected_action':reference},ensure_ascii=False)+'\n')
                    stream.write(json.dumps(row,ensure_ascii=False)+'\n')
    finally:
        if stream:stream.close()
        if labels:labels.close()
    if len(ids)!=args.episodes:raise RuntimeError(f'Requested {args.episodes} episodes, found only {len(ids)} in verified shards')
    report={'status':'passed','test_kind':'dataset parsing and split/alignment validation, not model accuracy','split':args.split,
            'episodes':len(ids),'episode_ids':ids,'steps':steps,'action_types':dict(action_counts),'first_screenshot_shape':shape,
            'verified_shards_available':len(list(DATA.glob('android_control-*.verified.json'))),'instruction_level':args.instruction_level,
            'history_source':'ground_truth_teacher_forced','model_score_produced':False}
    target=ROOT/'artifacts/gui-benchmarks/androidcontrol';target.mkdir(parents=True,exist_ok=True)
    (target/f'{args.split}-validation.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)

if __name__=='__main__':main()
