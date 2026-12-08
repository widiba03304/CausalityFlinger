#!/usr/bin/env python3
"""Audit frozen AndroidWorld-v3 sources, captures, target binding and GPU provenance."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,hashlib,json,pathlib,sys

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from androidworld_runtime import rebind
from androidworld_policy import observe
from androidworld_policy_v3 import target_state

def audit(out):
    from PIL import Image
    root=out/'androidworld';errors=[];counts=collections.Counter()
    load=lambda p:json.loads(p.read_text())
    summary=load(root/'summary.json');manifest=load(out/'execution-manifest.json');server=load(out/'inference-server.json')
    requests=manifest['device_requests']
    if [device for request in requests for device in request.get('DeviceIDs',[])]!=['7'] or any(request.get('Count',0)!=0 for request in requests):errors.append('GPU container exposure differs from physical 7 only')
    if summary['status']!='completed' or len(summary['rows'])!=12:errors.append('Incomplete 12-case suite')
    if load(root/'selection.json')!=load(ROOT/'artifacts/gemma-baseline-20261130/androidworld/selection.json'):errors.append('Different task instances')
    for name,digest in manifest['source_sha256'].items():
        if hashlib.sha256((out/'provenance'/name).read_bytes()).hexdigest()!=digest:errors.append('Frozen source changed: '+name)
        if hashlib.sha256((ROOT/'benchmarks'/name).read_bytes()).hexdigest()!=digest:errors.append('Current source differs: '+name)
    for result in summary['rows']:
        folder=root/result['task'];rows=sorted(folder.glob('[0-9][0-9][0-9].json'))
        if [p.stem for p in rows]!=[f'{i:03d}' for i in range(result['steps'])]:errors.append('Missing/noncontiguous step: '+result['task'])
        for p in rows:
            row=load(p);obs=row.get('observation');fresh=row.get('preflight_observation');counts['step_rows']+=1
            if obs is None and row['control_status']!='RUNTIME_ERROR':errors.append(str(p)+': unexplained missing observation')
            for suffix,capture in [('',obs),('.preflight',fresh)]:
                if not capture:continue
                counts['capture_pairs']+=1
                try:
                    forest=load(folder/(p.stem+suffix+'.forest.json'))
                    with Image.open(folder/(p.stem+suffix+'.png')) as saved:
                        frame=saved.convert('RGB')
                        expected=capture.get('capture',{}).get('frame_sha256')
                        if expected and hashlib.sha256(frame.tobytes()).hexdigest()!=expected:errors.append(str(p)+suffix+': frame hash')
                        rebuilt=observe(forest,frame.width,frame.height,capture['observation_id'])
                    if rebuilt['elements']!=capture['elements']:errors.append(str(p)+suffix+': forest/observation mismatch')
                except Exception as ex:errors.append(str(p)+suffix+': capture '+str(ex))
            for key in ('reply','verification_reply','requirements_reply'):
                if key not in row:continue
                reply=row[key];counts['model_replies']+=1
                if reply.get('gpu_policy',{}).get('physical_devices')!='7':errors.append(str(p)+': wrong GPU')
                if reply.get('model_load_count')!=1:errors.append(str(p)+': model reload')
                if reply.get('model_sha256')!=server['model_sha256']:errors.append(str(p)+': different weights')
                if reply.get('prompt_input_tokens_untemplated',0)>1830:errors.append(str(p)+': prompt budget')
                if reply.get('generation_settings',{}).get('semantic_regeneration') is not False:errors.append(str(p)+': semantic regeneration')
                counts['rejected_model_outputs']+=reply.get('status')!='ok'
                if key=='reply' and reply.get('status')!='ok' and row.get('executed_action'):errors.append(str(p)+': executed rejected actor output')
            execution=row.get('executed_action')
            if not execution or execution['kind']=='WAIT':continue
            counts['input_actions']+=1
            if not fresh:errors.append(str(p)+': no preflight');continue
            if fresh['consistency']!='STABLE_BRACKETED':errors.append(str(p)+': unstable execution')
            decision=row.get('controller_decision',row.get('reply',{}).get('decision'))
            try:
                rebound=rebind(decision,obs,fresh,allow_clock_updates=True)
                original=next((e for e in obs['elements'] if e['element_id']==decision.get('element_id')),None)
                if original and target_state(original,obs)!=target_state(rebound,fresh):errors.append(str(p)+': changed control state')
                if rebound:
                    for command in execution.get('commands',[]):
                        if command[0] in ('tap','tap_slider_fraction') and not (rebound['left']<=command[1]<rebound['right'] and rebound['top']<=command[2]<rebound['bottom']):errors.append(str(p)+': tap outside rebound target')
            except Exception as ex:errors.append(str(p)+': target replay '+str(ex))
            for ack in execution.get('acks',[]):
                counts['acknowledgments']+=1
                if ack['status']!=1:errors.append(str(p)+': failed device ACK')
    result={'status':'failed' if errors else 'passed','counts':dict(counts),'errors':errors,
        'limitations':['Pixel/tree timing is not atomic; counters can differ.','This audit checks trace integrity, not semantic task success.','Rejected model output and recoverable runtime errors remain part of benchmark results.']}
    (out/'trace-audit.json').write_text(json.dumps(result,indent=2)+'\n')
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('run',type=pathlib.Path);args=parser.parse_args()
    result=audit(args.run);print(json.dumps(result,indent=2));raise SystemExit(bool(result['errors']))

if __name__=='__main__':main()
