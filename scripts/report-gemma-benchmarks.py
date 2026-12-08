#!/usr/bin/env python3
"""Validate and summarize immutable first-baseline traces, including failed steps."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,datetime,hashlib,json,pathlib,statistics,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from gemma_policy import completion_score,target,label

def read(p):return json.loads(p.read_text())
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')

def check_prompt(reply,expected_goal):
    if 'prompt' not in reply:return
    data,_=json.JSONDecoder().raw_decode(reply['prompt']['user'])
    assert data['goal']==expected_goal
    assert not {'expected_action','reference','official_goal_score','official_agent_success'} & set(data)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=pathlib.Path,default=ROOT/'artifacts/gemma-baseline-20261130');args=parser.parse_args();out=args.output.resolve()
    cfg=read(out/'evaluation-config.json');offline=read(out/'androidcontrol/summary.json');world=read(out/'androidworld/summary.json')
    assert offline['status']==world['status']=='completed'
    assert world['task_instances']==len(cfg['androidworld']['tasks'])==12
    assert len(offline['selection_episodes'])==20
    policy_replies=[];world_rows=[]
    for name in cfg['androidworld']['tasks']:
        directory=out/'androidworld'/name;r=read(directory/'result.json')
        steps=[read(p) for p in sorted(directory.glob('[0-9]*.json'))]
        last=steps[-1]['reply'] if steps else {}
        oracle=r.get('official_goal_success');terminated=r.get('agent_done',False)
        score=completion_score(oracle or 0,last,terminated) if r['status']=='completed' else 0.
        predicted=last.get('decision',{}).get('action')
        signatures=[]
        for step in steps:
            reply=step['reply'];policy_replies.append(reply);n=target(reply,step['observation'])
            check_prompt(reply,r['goal'])
            signatures.append((reply.get('decision',{}).get('action'),label(n,step['observation']) if n else ''))
        streak=max((len(list(group)) for _,group in __import__('itertools').groupby(signatures)),default=0)
        world_rows.append({'task':name,'goal':r['goal'],'status':r['status'],'steps':r.get('steps',0),'budget':r['step_budget'],
            'official_goal_score':oracle,'scored_agent_success':score,'last_action':predicted,'last_reply_status':last.get('status'),
            'empty_observation_steps':sum(s['observation']['source_nodes']==0 for s in steps),
            'longest_repeated_decision_streak':streak,'declared_done_but_goal_unmet':predicted=='DONE' and oracle is not None and oracle<1.,
            'error':r.get('error'),'wall_seconds':r['wall_seconds']})
    offline_rows=[read(p) for p in (out/'androidcontrol/steps').rglob('*.json')]
    for r in offline_rows:check_prompt(r['reply'],r['instruction'])
    for level in ('high','low'):
        rows=[r for r in offline_rows if r['instruction_level']==level];summary=offline['levels'][level]
        assert len(rows)==summary['steps']==111 and sum(r['correct'] for r in rows)==summary['correct']
        assert set(r['episode_id'] for r in rows)==set(offline['selection_episodes'])
        summary['format_retries']=sum(r['reply'].get('format_retries',0) for r in rows)
        summary['error_codes']=dict(collections.Counter(r['reply'].get('error_code','UNKNOWN') for r in rows if r['reply']['status']!='ok'))
        summary['per_action']={kind:{'correct':sum(r['correct'] for r in rows if r['reference']['action_type']==kind),'total':sum(r['reference']['action_type']==kind for r in rows)} for kind in summary['reference_action_counts']}
    policy_replies.extend(r['reply'] for r in offline_rows)
    model=read(ROOT/'config/litert-lm.json')['model'];gpu_sets=[]
    for reply in policy_replies:
        assert reply['backend']=='NVIDIA WebGPU/Vulkan'
        assert reply['model_sha256']==model['sha256'] and reply['model_load_count']==1
        devices=set(reply['gpu_policy']['physical_devices'].split(','));assert devices<={'6','7'};gpu_sets.extend(devices)
    successes=sum(r['scored_agent_success']>=1 for r in world_rows);valid=sum(r['status']=='completed' for r in world_rows)
    report={'status':'completed','created_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'run_id':cfg['run_id'],'model':model,'inference':read(out/'inference-server.json'),
        'collection_order':['AndroidControl high','AndroidControl low','AndroidWorld'],
        'physical_gpus_used':sorted(set(gpu_sets)),'pixel_used':False,'cloud_model_used':False,
        'androidworld':{'task_instances':12,'seed':cfg['androidworld']['seed'],'evaluable':valid,'full_goal_successes':successes,
            'full_goal_success_rate_all_attempted':successes/12,'official_reward_mean_all_attempted':sum(r['scored_agent_success'] for r in world_rows)/12,
            'environment_or_execution_errors':12-valid,'empty_observation_steps':sum(r['empty_observation_steps'] for r in world_rows),
            'false_done_tasks':sum(r['declared_done_but_goal_unmet'] for r in world_rows),'rows':world_rows,
            'scope':'fixed 12/116 task subset, one instance each; official TaskEval plus valid DONE/STOP termination; error/budget termination is not completion'},
        'androidcontrol':offline,
        'trace_validation':{'policy_replies':len(policy_replies),'model_identity_and_physical_gpu_checks_passed':True,'no_current_label_sent_to_model':True},
        'execution_status':read(out/'execution-status.json') if (out/'execution-status.json').exists() else None,
        'limitations':['Fixed first baseline subset, not published full-suite/full-test scores','Text-only production policy; native click/vertical-scroll/DONE/STOP action space',
            'AndroidControl uses custom D.3-inspired bbox/equivalence matching, not an upstream official scoring binary','AndroidControl last-8 ground-truth history is teacher-forced',
            'Host runner and NVIDIA timing do not measure the Android production controller/Bridge or Pixel latency','Empty online observations and unsupported inputs remain recorded failures'],
        'provenance_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
            [ROOT/'config/gemma-benchmark-baseline.json',ROOT/'config/androidcontrol-objects.json',ROOT/'benchmarks/litert-requirements.lock',
             ROOT/'system_app/src/com/causalityflinger/agent/LocalPrompt.java',ROOT/'system_app/src/com/causalityflinger/agent/StepDecision.java',
             ROOT/'benchmarks/gemma_policy.py',ROOT/'benchmarks/serve_gemma_nvidia.py',out/'provenance/executed-runner.py']}}
    write(out/'results.json',report)
    doc=ROOT/'docs/guides/gemma-benchmark-results.md'
    high,low=offline['levels']['high'],offline['levels']['low']
    lines=['# Gemma 실제 GUI 벤치마크 · 2026-11-30','',
        '서버의 **물리 GPU 7번(TITAN RTX 24GB)**에서 Gemma 4 E2B IT를 LiteRT-LM 0.18.1의 WebGPU/Vulkan으로 실행했다. Pixel은 추론이나 조작에 사용하지 않았다.',
        '동일한 2.58GB 모델 파일의 SHA-256을 확인하고, 제품의 `LocalPrompt`·`StepDecision`·`ScrollAction` Java 소스와 AOSP JSON 구현을 수정 없이 JVM에서 재사용했다. Android parcel 대신 필드 DTO만 호스트용으로 만든다.','',
        '| 평가 | 범위 | 결과 |','| --- | --- | --- |',
        f'| AndroidWorld | 고정 12개 태스크 × 1 instance, seed 30 | 전체 목표 성공 {successes}/12 ({successes/12:.1%}), 평가 완료 {valid}/12 |',
        f'| AndroidControl 고수준 | test 20 episode, 111 step | {high["correct"]}/111 ({high["step_accuracy"]:.1%}) |',
        f'| AndroidControl 저수준 | 같은 test 20 episode, 111 step | {low["correct"]}/111 ({low["step_accuracy"]:.1%}) |','',
        '**전체 116개 태스크/전체 test split의 공식 점수가 아니다.** AndroidControl은 [논문 D.3](https://arxiv.org/html/2406.03679v1#A4.SS3)의 행동 종류·인자, 클릭 bbox, 명시적 Back·앱 실행 동등성을 참고한 별도 채점 구현이다. 정답 좌표를 포함하는 가장 작은 visible actionable bbox를 사용하며, 대상 주석/동등성의 차이 때문에 논문 수치와 직접 비교하지 않는다.','',
        '## 평가 조건','',
        '- 평가 전에 태스크 목록·seed·20개 episode 선택 방식과 생성 설정을 고정했다. test 결과를 보고 프롬프트나 표본을 조정하지 않았다.',
        '- 최대 context 2048, 출력 48 token, top-k 1, temperature 0, seed 0, thinking/MTP off. 형식이 잘못되면 같은 지시로 LLGuidance regex 재시도 1회. 모델은 서비스 시작 시 한 번 로드하고 평가 전체에서 유지했다.',
        '- 실제 수집 순서는 AndroidControl high → low → AndroidWorld였다. 요청마다 새 conversation을 만들고 KV 이력은 재사용하지 않는다. 모델/컴파일 캐시는 유지한다.',
        '- 입력은 접근성 텍스트다. 저장한 PNG는 검증용이며 모델에 제공하지 않는다. 최대 128 node·제품 label 제한을 유지한다.',
        '- 현재 제품 정책의 클릭·세로 스크롤·DONE/STOP만 제공한다. 앱 실행·뒤로·텍스트 입력·기다리기 등의 미지원 정답 행동도 평가에서 제외하지 않았다.',
        '- AndroidWorld는 공식 task 초기화·step budget(10×complexity)·홈 시작·TaskEval을 사용한다. 모델의 DONE만으로 성공 처리하지 않는다. 오류로 루프를 중단한 경우 완료 선언으로 인정하지 않는다.',
        '- AndroidControl은 원본 shard 순서에서 첫 test 20 episode의 모든 행동을 사용한다. high에는 전체 goal, low에는 현재 step instruction을 제공한다. 과거 정답 행동 마지막 8개는 teacher-forced 이력이며 현재 정답은 추론 요청에 포함하지 않는다.',
        '- 제품 PromptExecutionService·Bridge·커서·Pixel 실행 지연을 평가한 결과가 아니다. 모델 정책과 호스트 평가 루프를 평가한다.','',
        '## 관찰','',
        f'- AndroidControl 고수준 지시의 step 중앙값은 {high["median_wall_ms"]:.2f}ms, 저수준은 {low["median_wall_ms"]:.2f}ms였다. 상주 모델·컴파일/파일 캐시를 사용한 서버 요청 왕복 시간이며 Pixel 지연이 아니다.',
        f'- native 지원 행동 종류에 해당하는 79개 step에서는 고수준 {high["native_supported_correct"]}/79, 저수준 {low["native_supported_correct"]}/79였다. 일부 open_app/back은 클릭 동등성으로 별도 정답이 될 수 있으므로 이를 절대 성능 상한으로 해석하지 않는다.',
        f'- 고수준 형식 재시도 {high["format_retries"]}회, 저수준 {low["format_retries"]}회. 각 수준의 추론 오류 {high["inference_errors"]}개/{low["inference_errors"]}개도 분모에 포함했다.',
        f'- 온라인 평가에서 빈 접근성 관측 {report["androidworld"]["empty_observation_steps"]}단계, DONE 선언 후 목표 미달 {report["androidworld"]["false_done_tasks"]}개 태스크를 기록했다.',
        '- 로그에서 잘못된 앱 선택, 같은 대상 반복, 잘못된 완료 선언을 구분해 볼 수 있다. 예를 들어 ContactsAddContact에서는 실제로 Gmail을 두 번 선택한 뒤 Gmail 시작 화면에서 트리가 비어 종료됐다.','',
        '## AndroidWorld 태스크별 결과','',
        '| 태스크 | step/budget | 공식 goal score | 채점 성공 | 마지막 결정/상태 |',
        '| --- | --- | --- | --- | --- |']
    for r in world_rows:
        lines.append(f'| {r["task"]} | {r["steps"]}/{r["budget"]} | {r["official_goal_score"]} | {r["scored_agent_success"]} | {r["last_action"] or r["last_reply_status"]} |')
    lines+=['','## 기록과 재실행','',
        '- [전체 결과 JSON](../../artifacts/gemma-baseline-20261130/results.json) · [고정 평가 설정](../../artifacts/gemma-baseline-20261130/evaluation-config.json)',
        '- [AndroidWorld 원본 실행](../../artifacts/gemma-baseline-20261130/androidworld-run.log) · [태스크/seed/목표](../../artifacts/gemma-baseline-20261130/androidworld/selection.json)',
        '- [AndroidControl 요약](../../artifacts/gemma-baseline-20261130/androidcontrol/summary.json) · [고정 episode ID](../../artifacts/gemma-baseline-20261130/androidcontrol/selection.json)',
        '- 각 `androidworld/<task>/<step>.json` 및 `androidcontrol/steps/<high|low>/<episode>/<step>.json`에 관측, 실제 system/user 프롬프트, raw output, 검증된 결정, 재시도·시간·GPU 정보를 저장했다. 같은 이름의 PNG는 당시 화면이다.',
        '- 최초 연결 진단에서 발견한 regex provider 누락과 스냅샷 소실은 수정했다. 그 시도는 `diagnostic-invalid-adapter-trial/INVALID-RUN.json`으로 무효 표시해 점수에서 제외했다. 프롬프트·태스크·episode는 바꾸지 않았다.',
        '- 온라인 수집은 12개 공식 판정과 completed 요약을 모두 저장했지만 외부 실행 래퍼의 종료 코드는 143이었다. 종료 원인은 확정하지 못했다. 저장 자료 전체 검증과 완료 결과 재사용 명령은 0으로 종료했으며 사례 누락은 없었다. `execution-status.json`에 구분해 기록했다.',
        '- 앱 스냅샷 24개를 호스트 tar/checksum으로 보존하고, AVD 시작 시 공식 경로로 복원한다. 재부팅 후 복원 검사를 통과했다. SMS/VLC의 추가 초기화 경고는 환경 로그에 남아 있으며 이번 12개 태스크에 사용하지 않았다.',
        '- [GPU 제한](gpu-policy.md) · [환경 설치](gui-benchmarks.md) · [문서 목차](../README.md)','',
        '```bash',
        '# 터미널 1: GPU 7만 노출하는 추론 서버 (이미 상주 중이면 생략)',
        'python3 scripts/start-gemma-benchmark.py --gpu 7',
        '# 터미널 2: 같은 설정은 완료된 case를 재사용; 변경 실험은 새 출력 디렉터리 사용',
        'python3 scripts/gui-benchmarks.py start',
        'python3 scripts/gui-benchmarks.py exec -- python benchmarks/run_gemma_benchmarks.py --output artifacts/gemma-baseline-20261130',
        'python3 scripts/report-gemma-benchmarks.py',
        '```','',
        '[AndroidControl 행동 동등성 원문](https://arxiv.org/html/2406.03679v1#A4.SS3) · [LiteRT Linux GPU 경로](https://developers.google.com/edge/litert/next/gpu)']
    doc.write_text(('\n'.join(lines)+'\n').replace('artifacts/gemma-baseline-20261130',str(out.relative_to(ROOT))))
    print(json.dumps({'status':'completed','androidworld_full_successes':successes,'androidcontrol_high':high['correct'],'androidcontrol_low':low['correct'],'physical_gpus_used':report['physical_gpus_used']},ensure_ascii=False))

if __name__=='__main__':main()
