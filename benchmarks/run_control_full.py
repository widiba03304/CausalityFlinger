"""Entire AndroidControl test split, both levels, all action types in denominator."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,concurrent.futures,json,time,os,fcntl
from matrix_client import infer
from matrix_matching import score
from run_gemma_benchmarks import save
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True);parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());base=pathlib.Path(config['storage']);common=base/'common';out=base/args.model_id/'androidcontrol';out.mkdir(exist_ok=True)
    lock=(out/'worker.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);save(out/'worker-state.json',{'pid':os.getpid(),'benchmark':'androidcontrol','model':args.model_id})
    manifest=json.loads((common/'androidcontrol-selection.json').read_text());expected_episodes=set(manifest['episode_ids']);expected_steps=manifest['steps_per_level']
    if len(expected_episodes)!=1543 or manifest['shards']!=20:raise RuntimeError('Refusing partial AndroidControl test split')
    official=set(map(int,json.loads((base.parent/'androidcontrol/splits.json').read_text())['test']))
    if expected_episodes!=official:raise RuntimeError('Test episode identities differ from the official full split')
    subsplits={k:set(map(int,v)) for k,v in json.loads((base.parent/'androidcontrol/test_subsplits.json').read_text()).items()};groups={};started=time.monotonic()
    def report():save(out/'summary.json',{'status':'completed' if len(groups)==2 and all(v['steps']==expected_steps for v in groups.values()) else 'running','scope':'entire_official_test_split','expected_episodes':1543,'expected_steps_per_level':expected_steps,'levels':groups,'input':config.get('input_mode','accessibility_text_only'),'history':'ground_truth_teacher_forced_last_8','metric':'exact action/arguments and separate D.3-inspired smallest-actionable-bbox + explicit symmetric equivalences; not a certified official scorer','wall_seconds':time.monotonic()-started})
    for level in ('high','low'):
        dest=out/level;dest.mkdir(exist_ok=True);c=collections.Counter();episodes=collections.defaultdict(list);subcounts=collections.defaultdict(collections.Counter);seen=set()
        def account(row):
            key=(row['episode_id'],row['step'])
            if key in seen:raise RuntimeError('Duplicate prediction key')
            seen.add(key);c['steps']+=1;c['correct']+=row['score']['relaxed_correct'];c['exact_correct']+=row['score']['exact_correct'];c['inference_errors']+=row['reply']['status']!='ok';episodes[key[0]].append(row['score']['relaxed_correct']);c['action_'+row['reference']['action_type']]+=1
            if config.get('vision',{}).get('required') and row['reply'].get('image_input',{}).get('count')!=1:raise RuntimeError('Vision evaluation refuses a prediction without its actual image attachment')
            c['image_inputs']+=row['reply'].get('image_input',{}).get('count',0)
            for name,members in subsplits.items():
                if key[0] in members:subcounts[name]['steps']+=1;subcounts[name]['correct']+=row['score']['relaxed_correct']
            groups[level]={**dict(c),'step_accuracy':c['correct']/c['steps'],'exact_step_accuracy':c['exact_correct']/c['steps'],'episodes_with_predictions':len(episodes),'all_steps_correct_teacher_forced_episodes':sum(all(v) for v in episodes.values()),'subsplits':{k:dict(v) for k,v in subcounts.items()}}
        for path in sorted(dest.glob('*/[0-9][0-9][0-9].json')):account(json.loads(path.read_text()))
        def cases():
            with (common/'androidcontrol-features.jsonl').open() as f,(common/'androidcontrol-labels.jsonl').open() as g:
                for first,second in zip(f,g):
                    feature=json.loads(first);reference=json.loads(second)
                    key=(feature['episode_id'],feature['step'])
                    if key!=(reference['episode_id'],reference['step']):raise RuntimeError('Misaligned reference')
                    if key not in seen:yield feature,reference['reference']
        def predict(case):
            feature,reference=case;goal=feature['goal'] if level=='high' else feature['low_instruction'];began=time.monotonic()
            try:reply=infer(args.model_id,feature['observation'],goal,feature['history'],screenshot=feature['screenshot'])
            except Exception as error:raise RuntimeError('Inference transport failed; preserving unfinished cases for resume') from error
            result={'episode_id':feature['episode_id'],'step':feature['step'],'instruction_level':level,'instruction':goal,'reply':reply,'reference':reference,'score':score(reply,feature['observation'],reference),'screenshot':feature['screenshot'],'wall_ms':round((time.monotonic()-began)*1000,2)}
            save(dest/str(feature['episode_id'])/(f'{feature["step"]:03d}.json'),result);return result
        iterator=iter(cases())
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            pending=set()
            for _ in range(args.workers*2):
                try:pending.add(pool.submit(predict,next(iterator)))
                except StopIteration:break
            while pending:
                completed,pending=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
                for future in completed:
                    row=future.result();account(row)
                    if c['steps']%50==0:report();print('CONTROL_FULL',args.model_id,level,c['steps'],'/',expected_steps,'correct',c['correct'],flush=True)
                    try:pending.add(pool.submit(predict,next(iterator)))
                    except StopIteration:pass
        if c['steps']!=expected_steps or set(episodes)!=expected_episodes:raise RuntimeError('Incomplete full-test coverage')
        report()
    report();print('CONTROL_FULL_COMPLETE',args.model_id,flush=True)
if __name__=='__main__':main()
