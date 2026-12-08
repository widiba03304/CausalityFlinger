"""Claim independent tasks and aggregate immutable completed results exactly once."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import contextlib,fcntl,json,time

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.part');tmp.write_text(json.dumps(value,indent=2)+'\n');tmp.replace(path)

@contextlib.contextmanager
def claim(out,name):
    locks=out/'task-locks';locks.mkdir(exist_ok=True);stream=(locks/(name+'.lock')).open('a')
    acquired=False
    try:
        try:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);acquired=True
        except BlockingIOError:pass
        yield acquired and not (out/name/'result.json').exists()
    finally:
        if acquired:fcntl.flock(stream,fcntl.LOCK_UN)
        stream.close()

def summarize(out,names,config):
    with (out/'summary.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        results=[]
        for name in names:
            path=out/name/'result.json'
            if path.exists():
                row=json.loads(path.read_text())
                if row['task']!=name:raise RuntimeError('Task result identity mismatch')
                results.append(row)
        old=json.loads((out/'summary.json').read_text()) if (out/'summary.json').exists() else {}
        clock=out/'progress-clock.json'
        if not clock.exists():save(clock,{'start_epoch':time.time(),'elapsed_before_parallel':old.get('wall_seconds',0)})
        origin=json.loads(clock.read_text());count=len(results)
        scored=[x for x in results if x['status']=='completed' and x.get('official_agent_success') is not None]
        success=sum(x['official_agent_success'] for x in scored)
        summary={'status':'completed' if count==len(names) else 'running','scope':'all_registered_androidworld_tasks','input_mode':config.get('input_mode'),'image_required':config.get('vision',{}).get('required',False),'expected_tasks':len(names),'attempted_tasks':count,
                 'evaluator_errors':count-len(scored),'valid_official_trials':len(scored),'official_success_sum':success,'official_success_rate':success/len(scored) if scored else None,'fully_successful_tasks':sum(x['official_agent_success']==1 for x in scored),'goal_score_sum':sum(x.get('official_goal_success',0) for x in scored),
                 'completion':'actor_status_immediate','extra_completion_model_calls':0,'rows':results,'wall_seconds':origin['elapsed_before_parallel']+time.time()-origin['start_epoch'],
                 'execution':'independent_emulators_dynamic_task_claims','task_wall_seconds_sum':sum(x.get('wall_seconds',0) for x in results),'workers':[json.loads(f.read_text()) for f in sorted((out/'workers').glob('*.json'))]}
        save(out/'summary.json',summary);return summary
