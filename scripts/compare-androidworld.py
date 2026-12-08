#!/usr/bin/env python3
"""Compare completed AndroidWorld runs, requiring the same model and task instances."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,json,pathlib,statistics

ROOT=pathlib.Path(__file__).resolve().parents[1]

def load(folder,name):return json.loads((folder/name).read_text())

def metrics(folder):
    summary=load(folder,'androidworld/summary.json');counts=collections.Counter();latency=[];model_latency=[];all_model_latency=[]
    for path in sorted((folder/'androidworld').glob('*/[0-9][0-9][0-9].json')):
        row=json.loads(path.read_text());counts['steps']+=1;reply=row.get('reply',{})
        if reply:
            counts['policy_requests']+=1;counts['format_retries']+=reply.get('format_retries',0)
            counts['final_policy_errors']+=reply.get('status')!='ok';counts['capability_mismatch']+=reply.get('error_code')=='CAPABILITY_MISMATCH'
            if reply.get('host_wall_ms') is not None:latency.append(reply['host_wall_ms'])
            if reply.get('raw_responses'):
                counts['model_generation_requests']+=len(reply['raw_responses'])
                if reply.get('host_wall_ms') is not None:model_latency.append(reply['host_wall_ms'])
                if reply.get('host_wall_ms') is not None:all_model_latency.append(reply['host_wall_ms'])
            if reply.get('phase')=='act' and reply.get('prompt',{}).get('user'):
                try:counts['requests_with_masked_targets']+=any(not t.get('actions') for t in json.loads(reply['prompt']['user']).get('targets',[]))
                except (ValueError,TypeError):pass
        verifier=row.get('verification_reply',{})
        if verifier:
            counts['verifier_requests']+=1;counts['verifier_errors']+=verifier.get('status')!='ok';counts['verifier_format_retries']+=verifier.get('format_retries',0)
            if verifier.get('raw_responses'):
                counts['verifier_generation_requests']+=len(verifier['raw_responses'])
                if verifier.get('host_wall_ms') is not None:all_model_latency.append(verifier['host_wall_ms'])
        requirements=row.get('requirements_reply',{})
        if requirements:
            counts['requirements_requests']+=1;counts['requirements_errors']+=requirements.get('status')!='ok';counts['requirements_format_retries']+=requirements.get('format_retries',0)
            if requirements.get('raw_responses'):
                counts['requirements_generation_requests']+=len(requirements['raw_responses'])
                if requirements.get('host_wall_ms') is not None:all_model_latency.append(requirements['host_wall_ms'])
        counts['rejected_literal_completions']+=bool(verifier.get('verification',{}).get('rejected_completion'))
        counts['empty_observations']+=not bool(row.get('observation',{}).get('elements'))
        counts['observation_retries']+=row.get('control_status') in ('OBSERVATION_RETRY','REOBSERVE')
        counts['blocked_repeats']+=row.get('control_status')=='BLOCKED_REPEAT'
        counts['preflight_rejections']+=row.get('error') in ('STALE_OR_AMBIGUOUS_TARGET','TARGET_MISSING','FOREGROUND_CHANGED','PREFLIGHT_NOT_STABLE','PREFLIGHT_STATE_CHANGED','PREFLIGHT_MODAL_CHANGED','PREFLIGHT_CONTROL_STATE_CHANGED')
        counts['executed_actions']+=bool(row.get('executed_action'));counts['runtime_errors']+=row.get('control_status')=='RUNTIME_ERROR'
        counts['recovery_actions_executed']+=row.get('control_status')=='RECOVERY_EXECUTED'
        counts['already_set_no_ops']+=row.get('control_status')=='ALREADY_SET_NO_OP'
        counts['clock_label_updates']+=bool(row.get('executed_action',{}).get('clock_label_update'))
        counts['scheduled_control_recoveries']+=bool(row.get('recovery_scheduled'))
        for capture in (row.get('observation',{}),row.get('preflight_observation',{})):
            attempts=capture.get('capture',{}).get('attempts',[])
            counts['capture_retry_attempts']+=max(0,len(attempts)-1)
            counts['unstable_geometry_samples']+=sum(a.get('geometry_stable') is False for a in attempts)
            counts['unstable_pixel_samples']+=sum(a.get('changed_pixel_fraction',0)>=.015 for a in attempts)
            counts['empty_tree_samples']+=sum(a.get('nodes')==0 for a in attempts)
    rows=summary['rows'];done_failures=0
    for row in rows:
        step_files=sorted((folder/'androidworld'/row['task']).glob('[0-9][0-9][0-9].json'))
        last=json.loads(step_files[-1].read_text()) if step_files else {}
        done_failures+=bool(row.get('agent_done')) and last.get('reply',{}).get('decision',{}).get('action')=='DONE' and row.get('official_goal_success',0)==0
    return {'task_instances':len(rows),'completed_evaluations':summary['completed_evaluations'],'evaluation_errors':summary['errors'],
        'official_success_sum':sum(r.get('official_agent_success',0) for r in rows),'official_goal_success_sum':sum(r.get('official_goal_success',0) for r in rows),
        'fully_achieved_goal_tasks':sum(r.get('official_goal_success',0)==1 for r in rows),
        'partially_achieved_goal_tasks':sum(0<r.get('official_goal_success',0)<1 for r in rows),
        'fully_succeeded_agent_tasks':sum(r.get('official_agent_success',0)==1 for r in rows),
        'partially_succeeded_agent_tasks':sum(0<r.get('official_agent_success',0)<1 for r in rows),
        'false_done_tasks':done_failures,**dict(counts),'median_policy_request_ms':statistics.median(latency) if latency else None,
        'median_model_request_ms':statistics.median(model_latency) if model_latency else None,
        'median_all_model_request_ms':statistics.median(all_model_latency) if all_model_latency else None,
        'total_model_generation_requests':counts['model_generation_requests']+counts['verifier_generation_requests']+counts['requirements_generation_requests'],
        'verified_done_tasks':sum(r.get('termination')=='verified_done' for r in rows),
        'false_verified_completions':sum(r.get('termination')=='verified_done' and r.get('official_goal_success',0)==0 for r in rows),
        'task_wall_seconds':sum(r['wall_seconds'] for r in rows)}

def compare(baseline,candidate,allowed_inference_changes=()):
    bs=load(baseline,'androidworld/summary.json');cs=load(candidate,'androidworld/summary.json')
    if bs['status']!='completed' or cs['status']!='completed':raise ValueError('Both runs must be complete')
    if load(baseline,'androidworld/selection.json')!=load(candidate,'androidworld/selection.json'):raise ValueError('Different task instances/seeds/budgets')
    bc=load(baseline,'evaluation-config.json');cc=load(candidate,'evaluation-config.json')
    changes={k:{'baseline':bc['inference'].get(k),'candidate':cc['inference'].get(k)} for k in set(bc['inference'])|set(cc['inference']) if bc['inference'].get(k)!=cc['inference'].get(k)}
    allowed=set(allowed_inference_changes)&{'max_output_tokens','constrained_decoding'}
    if not set(changes)<=allowed:raise ValueError('Unacknowledged inference settings changed: '+str(sorted(changes)))
    bi=load(baseline,'inference-server.json');ci=load(candidate,'inference-server.json')
    if bi['model_sha256']!=ci['model_sha256']:raise ValueError('Different model weights')
    if set(r['task'] for r in bs['rows'])!=set(r['task'] for r in cs['rows']):raise ValueError('Different task coverage')
    old={r['task']:r for r in bs['rows']};pairs=[]
    for r in cs['rows']:
        previous=old[r['task']];pairs.append({'task':r['task'],'baseline_success':previous.get('official_agent_success',0),
            'candidate_success':r.get('official_agent_success',0),'baseline_goal_success':previous.get('official_goal_success',0),
            'candidate_goal_success':r.get('official_goal_success',0),'baseline_steps':previous['steps'],'candidate_steps':r['steps'],
            'candidate_termination':r.get('termination',r.get('status'))})
    bm,cm=metrics(baseline),metrics(candidate)
    return {'baseline':str(baseline),'candidate':str(candidate),'same_model_sha256':bi['model_sha256'],
        'same_task_instances':True,'same_inference_settings':not bool(changes),'inference_setting_changes':changes,'baseline_metrics':bm,'candidate_metrics':cm,
        'success_rate_delta_percentage_points':100*(cm['official_success_sum']/cm['task_instances']-bm['official_success_sum']/bm['task_instances']),
        'tasks':pairs,'scope':'Combined host observation/action/prompt-contract/control change; not a per-factor ablation or unseen held-out model score. AndroidControl and product Bridge not rerun.'}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--baseline',type=pathlib.Path,default=ROOT/'artifacts/gemma-baseline-20261130');parser.add_argument('--candidate',type=pathlib.Path,required=True)
    parser.add_argument('--allow-inference-change',action='append',choices=['max_output_tokens','constrained_decoding'],default=[]);parser.add_argument('--output',type=pathlib.Path);args=parser.parse_args()
    result=compare(args.baseline,args.candidate,args.allow_inference_change);(args.output or args.candidate/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
