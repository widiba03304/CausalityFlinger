"""Full released InfiGUI-R1 AndroidControl protocol, unmodified reference scoring."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,concurrent.futures,fcntl,hashlib,json,os,time
from matrix_client import infer
from reference_control_metrics import score
from run_gemma_benchmarks import save
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True);parser.add_argument('--workers',type=int,default=4);args=parser.parse_args()
    config=json.loads((ROOT/'config/gui-benchmark-standard.json').read_text());base=pathlib.Path(config['storage']);common=base/'common';out=base/args.model_id/'androidcontrol';out.mkdir(exist_ok=True)
    lock=(out/'worker.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while not (common/'reference-ready.json').exists():time.sleep(5)
    manifest=json.loads((common/'reference-ready.json').read_text());expected=manifest['steps_per_level']
    if manifest['episodes']!=1543 or expected!=8444:raise RuntimeError('Refusing partial reference dataset')
    for name,key in [('reference-features.jsonl','features_sha256'),('reference-labels.jsonl','labels_sha256')]:
        if hashlib.sha256((common/name).read_bytes()).hexdigest()!=manifest[key]:raise RuntimeError('Reference dataset hash mismatch')
    if manifest['author_release']['archive_sha256']!='731037cf4f7e9a9f75ddf8cb58b4041e24118b785aaa4651d6d479d066d0f061':raise RuntimeError('Wrong author dataset release')
    groups={};started=time.monotonic();subs={k:set(map(int,v)) for k,v in json.loads((base.parent/'androidcontrol/test_subsplits.json').read_text()).items()}
    def report():save(out/'summary.json',{'status':'completed' if len(groups)==2 and all(v['steps']==expected for v in groups.values()) else 'running','scope':'entire_released_InfiGUI_R1_test_set','expected_episodes':1543,'expected_steps_per_level':expected,'levels':groups,'input':'screenshot_only','history':'full author-provided ground-truth history','low_level_includes_high_level_goal':True,'metric':'unmodified pinned InfiGUI-R1 evaluator: Type/Full Step SR/Grounding','original_androidcontrol_paper_identical':False,'wall_seconds':time.monotonic()-started})
    for level in ('high','low'):
        dest=out/level;dest.mkdir(exist_ok=True);seen=set();counts=collections.Counter();subcounts=collections.defaultdict(collections.Counter)
        def account(row):
            key=(row['episode_id'],row['step'])
            if key in seen:raise RuntimeError('Duplicate reference prediction')
            seen.add(key);s=row['score'];counts['steps']+=1;counts['correct']+=s['step_success'];counts['type_correct']+=s['type_match'];counts['inference_errors']+=s['parse_error'];counts['click_denominator']+=s['reference_click_counted'];counts['correct_click']+=s['correct_click'];counts['image_inputs']+=row['reply'].get('image_input',{}).get('count',0)
            if row['reply'].get('image_input',{}).get('count')!=1:raise RuntimeError('Actual screenshot attachment is mandatory')
            for k,ids in subs.items():
                if key[0] in ids:subcounts[k]['steps']+=1;subcounts[k]['correct']+=s['step_success']
            groups[level]={**dict(counts),'step_accuracy':counts['correct']/counts['steps'],'type_match_accuracy':counts['type_correct']/counts['steps'],'grounding_accuracy':counts['correct_click']/counts['click_denominator'] if counts['click_denominator'] else None,'subsplits':{k:dict(v) for k,v in subcounts.items()}}
        for f in sorted(dest.glob('*/[0-9][0-9][0-9].json')):account(json.loads(f.read_text()))
        def cases():
            with (common/'reference-features.jsonl').open() as a,(common/'reference-labels.jsonl').open() as b:
                for first,second in zip(a,b):
                    x=json.loads(first);y=json.loads(second);key=(x['episode_id'],x['step'])
                    if key!=(y['episode_id'],y['step']):raise RuntimeError('Misaligned reference labels')
                    if key not in seen:yield x,y['reference']
        def predict(pair):
            x,reference=pair;obs={'width':x['width'],'height':x['height'],'elements':[]};reply=infer(args.model_id,obs,x[level],screenshot=x['screenshot'],purpose='reference_control')
            row={'episode_id':x['episode_id'],'step':x['step'],'instruction_level':level,'reply':reply,'reference':reference,'score':score(reply,reference,x['width'],x['height']),'screenshot':x['screenshot']};save(dest/str(x['episode_id'])/(f'{x["step"]:03d}.json'),row);return row
        iterator=iter(cases())
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            pending=set()
            for _ in range(args.workers*2):
                try:pending.add(pool.submit(predict,next(iterator)))
                except StopIteration:break
            while pending:
                complete,pending=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
                for future in complete:
                    account(future.result())
                    if counts['steps']%50==0:report();print('REFERENCE_CONTROL',args.model_id,level,counts['steps'],'/',expected,flush=True)
                    try:pending.add(pool.submit(predict,next(iterator)))
                    except StopIteration:pass
        if counts['steps']!=expected or len({x[0] for x in seen})!=1543:raise RuntimeError('Incomplete full reference coverage')
        report()
    report()
if __name__=='__main__':main()
