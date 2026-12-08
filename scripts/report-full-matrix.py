#!/usr/bin/env python3
"""Report full coverage explicitly; never label a partial model result as final."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,fcntl,json,pathlib,time,datetime
ROOT=pathlib.Path(__file__).resolve().parents[1]
def report(config_path=None):
    config=json.loads(pathlib.Path(config_path or ROOT/'config/gui-benchmark-matrix.json').read_text());out=pathlib.Path(config['storage']);rows=[]
    def read(path):return json.loads(path.read_text()) if path.exists() else {}
    expected=read(out/'common/androidcontrol-selection.json').get('steps_per_level',8444)
    for model in config['models']:
        folder=out/model['id'];world=read(folder/'androidworld/summary.json');control=read(folder/'androidcontrol/summary.json');state=read(folder/'state.json')
        levels={name:{'steps':control.get('levels',{}).get(name,{}).get('steps',0),'expected_steps':expected,'accuracy':control.get('levels',{}).get(name,{}).get('step_accuracy') if control.get('levels',{}).get(name,{}).get('steps')==expected else None} for name in ('high','low')}
        stage=state.get('stage','queued_not_started')
        if stage=='failed' and (state.get('error') or '').startswith('Matrix interrupted'):stage='interrupted'
        rows.append({'model':model['id'],'quantization':model['quantization'],'stage':stage,'error':state.get('error'),
            'androidworld':{'attempted':world.get('attempted_tasks',0),'valid':world.get('valid_official_trials',world.get('attempted_tasks',0)-world.get('evaluator_errors',0)),'expected':116,'official_success_rate':world.get('official_success_rate') if world.get('attempted_tasks')==116 and not world.get('evaluator_errors') else None,'evaluator_errors':world.get('evaluator_errors',0),'workers':[read(p) for p in sorted((folder/'androidworld/workers').glob('*.json'))]},'androidcontrol':levels})
    complete=all(r['androidworld']['attempted']==116 and all(v['steps']==expected for v in r['androidcontrol'].values()) for r in rows)
    status=('completed_with_errors' if any(r['androidworld']['evaluator_errors'] for r in rows) else 'completed') if complete else ('failed' if any(r['stage']=='failed' for r in rows) else 'interrupted' if any(r['stage']=='interrupted' for r in rows) else 'running_or_queued')
    preparation=read(out/'preparation-state.json')
    if preparation.get('status') in ('running','failed'):status='preparing_data' if preparation['status']=='running' else 'failed'
    report={'status':status,'updated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':{'conditions':len(config['models']),'model_size_variants':len({(m['family'],m['size_class']) for m in config['models']}),'input_mode':config.get('input_mode'),'androidworld_tasks_per_model':116,'androidcontrol_test_episodes':1543,'androidcontrol_steps_per_level':expected,'levels':['high','low']},'rows':rows}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    lines=['# 전체 벤치마크 모델 비교','',f'갱신: {report["updated_utc"]}. 상태: {report["status"]}. 해당 벤치마크/지시 수준의 전체 처리가 끝나야 점수를 표시합니다.','', '`failed`: 평가 프로그램 오류. `interrupted`: 다른 실행 오류 등으로 함께 중단. 모델의 태스크 오답과 구분합니다.','', '| 모델·양자화 | 상태 | World 정상 채점 | World 오류 | 전체 World 점수 | Control high 진행률 | 전체 high 점수 | Control low 진행률 | 전체 low 점수 | 중단 이유 |','| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |']
    pct=lambda v:'—' if v is None else f'{v:.2%}'
    for r in rows:
        w=r['androidworld'];h=r['androidcontrol']['high'];l=r['androidcontrol']['low'];error=(r['error'] or '').replace('|','/').replace('\n',' ');lines.append(f'| {r["model"]} | {r["stage"]} | {w["valid"]}/116 | {w["evaluator_errors"]} | {pct(w["official_success_rate"])} | {h["steps"]}/{expected} | {pct(h["accuracy"])} | {l["steps"]}/{expected} | {pct(l["accuracy"])} | {error} |')
    interruption=read(out/'INTERRUPTED.json')
    if interruption:lines+=['',f'중단 원인: {interruption["cause"]}',f'수정 후 새 실행: [{pathlib.Path(interruption["successor_run"]).name}](../{pathlib.Path(interruption["successor_run"]).name}/report.md). 이전 예측을 섞지 않습니다.']
    reference=config.get('androidcontrol',{}).get('protocol')=='InfiGUI-R1 released AndroidControl evaluation'
    lines+=['',('AndroidControl uses the pinned, unmodified InfiGUI-R1 published evaluator and released test data (Full Step SR). This is NOT an exact reproduction of the original AndroidControl paper’s private SeqIO protocol. AndroidWorld runs and aggregates with upstream suite_utils.run/process_episodes.' if reference else 'AndroidControl accuracy uses the documented custom D.3-inspired matcher. World evaluator errors must be checked before treating its score as a valid benchmark result.')]
    if preparation.get('detail'):lines+=['',preparation['detail']]
    phase=read(out/'parallel-migration/phase.json')
    if phase:
        lines+=['',f'독립 에뮬레이터 4개: Qwen 3개 / Gemma 1개. 병렬 전환 전 완료된 World {phase["preserved_world_results"]}개, Control {phase["preserved_control_predictions"]}개 결과를 보존하고 이어서 실행합니다.','', '| 모델 | 에뮬레이터 | worker 상태 | 현재 태스크 |','| --- | ---: | --- | --- |']
        for row in rows:
            for w in row['androidworld']['workers']:lines.append(f'| {row["model"]} | {w["slot"]} | {w["stage"]} | {w.get("task") or "—"} |')
    elif reference:
        ready=read(out/'common/reference-ready.json');lines+=['',f'공개 레퍼런스 데이터 준비: {ready.get("status","검증·준비 중")}. 기존 개발 실행의 예측은 새 평가에 재사용하지 않습니다.','', '| 모델 | 에뮬레이터 | worker 상태 | 현재 태스크 |','| --- | ---: | --- | --- |']
        for row in rows:
            for w in row['androidworld']['workers']:lines.append(f'| {row["model"]} | {w["slot"]} | {w["stage"]} | {w.get("task") or "—"} |')
    (out/'report.md').write_text('\n'.join(lines)+'\n');return report,lines
def coordinator_running(config_path):
    config=json.loads(pathlib.Path(config_path or ROOT/'config/gui-benchmark-matrix.json').read_text())
    lock=pathlib.Path(config['storage'])/'matrix.lock'
    if not lock.exists():return False
    with lock.open() as stream:
        try:fcntl.flock(stream,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:return True
    return False
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--watch',action='store_true');parser.add_argument('--config',type=pathlib.Path);args=parser.parse_args()
    while True:
        result,lines=report(args.config);print('\n'.join(lines),flush=True)
        if not args.watch or (result['status'] in ('completed','completed_with_errors','failed','interrupted') and not coordinator_running(args.config)):break
        time.sleep(30)
if __name__=='__main__':main()
