"""Frozen first baseline on real AndroidWorld tasks and AndroidControl test episodes."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,collections,hashlib,json,pathlib,statistics,time,traceback
from gemma_policy import infer,observation,target,label,completion_score

ROOT=pathlib.Path(__file__).resolve().parents[1]

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(path.suffix+'.part')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n');temp.replace(path)

def history_action(action):
    kind=action.get('action_type','')
    return {'action':{'click':'CLICK_ELEMENT','scroll':'SCROLL_'+action.get('direction','').upper()}.get(kind,kind.upper()),
            'label':action.get('text',action.get('app_name',kind+((' '+action['direction']) if 'direction' in action else '')))}

def all_nodes(forest):
    return [n for w in forest.get('windows',[]) for n in w.get('tree',{}).get('nodes',[])]

def bbox_match(predicted,expected,forest):
    if predicted['action_type']!=expected['action_type']:return False,None
    if expected['action_type']=='scroll':return predicted.get('direction')==expected.get('direction'),None
    if expected['action_type']!='click':return predicted==expected,None
    x,y=expected['x'],expected['y'];boxes=[]
    for n in all_nodes(forest):
        b=n.get('bounds_in_screen',{});l,t,r,d=[b.get(k,0) for k in ('left','top','right','bottom')]
        if n.get('is_visible_to_user') and (n.get('is_clickable') or any(a.get('id')==16 for a in n.get('actions',[]))) and l<=x<r and t<=y<d:
            boxes.append(((r-l)*(d-t),(l,t,r,d)))
    if boxes:
        _,box=min(boxes);l,t,r,d=box
        return l<=predicted['x']<r and t<=predicted['y']<d,list(box)
    return (predicted['x']==x and predicted['y']==y),None

def offline_score(reply,obs,reference,forest):
    node=target(reply,obs);decision=reply.get('decision',{});action=decision.get('action')
    if reply.get('status')!='ok':return {'correct':False,'predicted':None,'reason':'inference_error'}
    if action=='CLICK_ELEMENT' and node:
        predicted={'action_type':'click','x':(node['left']+node['right'])//2,'y':(node['top']+node['bottom'])//2}
        name=reference.get('app_name','').strip().casefold()
        texts=[e[key].strip().casefold() for e in obs['elements'] for key in ('text','content_description') if e['element_id']==node['element_id']]
        if reference['action_type']=='open_app' and name and name in texts:return {'correct':True,'predicted':predicted,'reason':'open_app_click_equivalence'}
        if reference['action_type']=='navigate_back' and 'back' in texts:return {'correct':True,'predicted':predicted,'reason':'back_click_equivalence'}
    elif action in ('SCROLL_DOWN','SCROLL_UP'):
        predicted={'action_type':'scroll','direction':'down' if action=='SCROLL_DOWN' else 'up'}
    else:predicted={'action_type':'terminate','goal_status':'successful' if action=='DONE' else 'infeasible'}
    correct,box=bbox_match(predicted,reference,forest)
    return {'correct':correct,'predicted':predicted,'reference_bbox':box,'reason':'type_and_arguments'}

def androidcontrol(out,config):
    cached=out/'androidcontrol/summary.json'
    if cached.exists():
        report=json.loads(cached.read_text());cfg=config['androidcontrol']
        if report.get('status')=='completed' and len(report.get('selection_episodes',[]))==cfg['episodes'] and set(report.get('levels',{}))==set(cfg['instruction_levels']):
            print('ANDROIDCONTROL: all frozen episode results are already complete; preserving original timing and traces.',flush=True)
            return report
    from androidcontrol_tools import records,decoded_steps
    cfg=config['androidcontrol'];dest=out/'androidcontrol';dest.mkdir(parents=True,exist_ok=True)
    rows=[];manifest=[];started=time.monotonic();data=[]
    # Fix episode IDs before the first model call, without filtering actions/apps.
    for episode_id,fields in records(cfg['split'],cfg['episodes']):
        data.append((episode_id,fields));manifest.append(episode_id)
    if len(data)!=cfg['episodes']:raise RuntimeError('Incomplete selected dataset sample')
    save(dest/'selection.json',{'episode_ids':manifest,'selection':cfg['selection'],'split':cfg['split']})
    for level in cfg['instruction_levels']:
        for episode_id,fields in data:
            for row,png in decoded_steps(episode_id,fields,level):
                key=f'{level}/{episode_id}/{row["step"]:03d}';path=dest/'steps'/key
                if path.with_suffix('.json').exists():
                    rows.append(json.loads(path.with_suffix('.json').read_text()));continue
                obs=observation(row['accessibility_forest'],row['screen_width'],row['screen_height'],key)
                history=[history_action(a) for a in row['previous_actions'][-8:]]
                began=time.monotonic();reply=infer(obs,row['instruction'],history)
                result={'episode_id':episode_id,'step':row['step'],'instruction_level':level,'instruction':row['instruction'],
                    'history_source':'ground_truth_teacher_forced','observation':obs,'history':history,'reply':reply,
                    'reference':row['expected_action'],'wall_ms':round((time.monotonic()-began)*1000,2),
                    **offline_score(reply,obs,row['expected_action'],row['accessibility_forest'])}
                result['native_action_supported']=row['expected_action']['action_type']=='click' or (row['expected_action']['action_type']=='scroll' and row['expected_action'].get('direction') in ('up','down'))
                path.parent.mkdir(parents=True,exist_ok=True);path.with_suffix('.png').write_bytes(png);save(path.with_suffix('.json'),result);rows.append(result)
                print('ANDROIDCONTROL',level,episode_id,row['step'],reply.get('decision',reply.get('error_code')),result['correct'],flush=True)
                write_offline_summary(dest,rows,manifest,started,status='running')
    return write_offline_summary(dest,rows,manifest,started,status='completed')

def write_offline_summary(dest,rows,manifest,started,status):
    groups={}
    for level in ('high','low'):
        selected=[r for r in rows if r['instruction_level']==level]
        if not selected:continue
        counts=collections.Counter(r['reference']['action_type'] for r in selected)
        supported=[r for r in selected if r['native_action_supported']]
        per_episode={i:[r for r in selected if r['episode_id']==i] for i in manifest}
        groups[level]={'steps':len(selected),'correct':sum(r['correct'] for r in selected),'step_accuracy':sum(r['correct'] for r in selected)/len(selected),
            'native_supported_steps':len(supported),'native_supported_correct':sum(r['correct'] for r in supported),
            'inference_errors':sum(r['reply'].get('status')!='ok' for r in selected),'reference_action_counts':dict(counts),
            'all_steps_correct_episodes':sum(bool(v) and all(r['correct'] for r in v) for v in per_episode.values()),
            'median_wall_ms':statistics.median(r['wall_ms'] for r in selected)}
    report={'status':status,'benchmark':'AndroidControl','split':'test','selection_episodes':manifest,'levels':groups,
        'input_mode':'accessibility_text_only','history_source':'ground_truth_teacher_forced','wall_seconds':round(time.monotonic()-started,2),
        'metric':'custom D.3-inspired type/arguments + smallest actionable reference bbox + explicit back/open_app equivalences',
        'published_full_test_score':False,'no_test_prompt_tuning':True}
    save(dest/'summary.json',report);return report

def androidworld(out,config):
    cached=out/'androidworld/summary.json'
    if cached.exists():
        report=json.loads(cached.read_text())
        if report.get('status')=='completed' and {r['task'] for r in report.get('rows',[])}==set(config['androidworld']['tasks']):
            print('ANDROIDWORLD: all frozen task results are already complete; preserving original timing and traces.',flush=True)
            return report
    from absl import flags,logging
    from android_world import registry,suite_utils,episode_runner
    from android_world.agents import base_agent
    from android_world.env import env_launcher,adb_utils,json_action
    from google.protobuf.json_format import MessageToDict
    from PIL import Image
    if not flags.FLAGS.is_parsed():flags.FLAGS(['gemma_benchmark'])
    logging.set_verbosity(logging.WARNING)
    cfg=config['androidworld'];dest=out/'androidworld';dest.mkdir(parents=True,exist_ok=True)
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb',emulator_setup=False)
    rows=[];started=time.monotonic()
    class Agent(base_agent.EnvironmentInteractingAgent):
        def __init__(self,env,task_dir):
            super().__init__(env,'Gemma-production-policy-NVIDIA',transition_pause=None);self.task_dir=task_dir;self.history=[];self.count=0;self.previous=None;self.last_reply={}
        def step(self,goal):
            state=self.get_post_transition_state();key=f'{self.count:03d}';self.count+=1
            forest=MessageToDict(state.forest,preserving_proto_field_name=True)
            obs=observation(forest,state.pixels.shape[1],state.pixels.shape[0],key)
            signature=json.dumps([{k:v for k,v in e.items() if k not in ('element_id','parent_id')} for e in obs['elements']],sort_keys=True)
            if self.history and self.history[-1]['action'].startswith('SCROLL'):
                self.history[-1]['visible_content_changed']=signature!=self.previous
            self.previous=signature
            Image.fromarray(state.pixels).save(self.task_dir/(key+'.png'))
            reply=infer(obs,goal,self.history);self.last_reply=reply;row={'step':self.count-1,'observation':obs,'history':self.history[-8:].copy(),'reply':reply}
            done=True
            if reply.get('status')=='ok':
                action=reply['decision']['action'];node=target(reply,obs)
                if action=='CLICK_ELEMENT' and node:
                    x=max(0,min(obs['width']-1,(node['left']+node['right'])//2));y=max(0,min(obs['height']-1,(node['top']+node['bottom'])//2))
                    row['executed_action']={'action_type':'click','x':x,'y':y}
                    self.env.execute_action(json_action.JSONAction(**row['executed_action']));done=False
                elif action in ('SCROLL_DOWN','SCROLL_UP') and node:
                    left=max(1,node['left']);right=min(obs['width']-2,node['right']-1);top=max(1,node['top']);bottom=min(obs['height']-2,node['bottom']-1)
                    upper=top+(bottom-top)*.22;lower=top+(bottom-top)*.78;x=int((left+right)/2)
                    y,y2=(lower,upper) if action=='SCROLL_DOWN' else (upper,lower)
                    command=['shell','input','swipe',str(x),str(int(y)),str(x),str(int(y2)),'420']
                    row['executed_action']={'action_type':'scroll','direction':'down' if action=='SCROLL_DOWN' else 'up','adb_command':command}
                    adb_utils.check_ok(adb_utils.issue_generic_request(command,self.env.controller));done=False
                self.history.append({'action':action,'label':label(node,obs) if action=='CLICK_ELEMENT' and node else action})
            save(self.task_dir/(key+'.json'),row)
            print('ANDROIDWORLD_STEP',self.task_dir.name,key,reply.get('decision',reply.get('error_code')),flush=True)
            return base_agent.AgentInteractionResult(done=done,data={'step_artifact':str((self.task_dir/(key+'.json')).relative_to(out)),'policy_status':reply.get('status')})
    try:
        from android_world.env.setup_device import setup
        expected={app.package_name() for app in setup._APPS}
        listing=adb_utils.issue_generic_request(['shell','ls','/data/data/android_world/snapshots'],env.controller).generic.output.decode()
        if not expected<=set(listing.split()):raise RuntimeError('OFFICIAL_APP_SNAPSHOTS_MISSING: repair environment before scoring')
        tasks=registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
        selected={name:tasks[name] for name in cfg['tasks']}
        suite=suite_utils.create_suite(selected,n_task_combinations=1,seed=cfg['seed'],env=env)
        save(dest/'selection.json',{'seed':cfg['seed'],'tasks':[{'name':t.name,'params':t.params,'goal':t.goal,'step_budget':suite_utils._allocate_step_budget(t.complexity)} for instances in suite.values() for t in instances]})
        for name,instances in suite.items():
            task=instances[0];task_dir=dest/name;task_dir.mkdir(parents=True,exist_ok=True);result_path=task_dir/'result.json'
            if result_path.exists():rows.append(json.loads(result_path.read_text()));continue
            result={'task':name,'goal':task.goal,'params':task.params,'step_budget':suite_utils._allocate_step_budget(task.complexity),'status':'running'}
            agent=Agent(env,task_dir);began=time.monotonic();phase='initialization'
            try:
                task.initialize_task(env);phase='agent'
                episode=episode_runner.run_episode(task.goal,agent,max_n_steps=result['step_budget'],start_on_home_screen=task.start_on_home_screen)
                phase='official_evaluation';oracle=task.is_successful(env)
                declared=episode.done and agent.last_reply.get('status')=='ok' and agent.last_reply.get('decision',{}).get('action') in ('DONE','STOP')
                result.update(status='completed',episode_terminated=episode.done,agent_done=declared,official_goal_success=oracle,
                    official_agent_success=completion_score(oracle,agent.last_reply,episode.done),steps=agent.count)
            except Exception as error:
                result.update(status='error',phase=phase,error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc(),steps=agent.count)
            finally:
                if task.initialized:
                    try:task.tear_down(env)
                    except Exception as error:result['cleanup_error']=str(error)
            result['wall_seconds']=round(time.monotonic()-began,2);save(result_path,result);rows.append(result)
            print('ANDROIDWORLD_RESULT',json.dumps(result,ensure_ascii=False),flush=True)
            write_world_summary(dest,rows,started,status='running')
    finally:env.close()
    return write_world_summary(dest,rows,started,status='completed')

def write_world_summary(dest,rows,started,status):
    complete=[r for r in rows if r['status']=='completed'];errors=[r for r in rows if r['status']=='error']
    success=sum(r.get('official_agent_success',0.) for r in rows)
    report={'status':status,'benchmark':'AndroidWorld','task_instances':len(rows),'completed_evaluations':len(complete),'errors':len(errors),
        'official_success_sum':success,'success_rate_all_attempted':success/len(rows) if rows else 0.,'success_rate_evaluable':success/len(complete) if complete else None,
        'rows':rows,'wall_seconds':round(time.monotonic()-started,2),'published_full_suite_score':False,
        'agent':'unmodified production compact policy, server runner; product Bridge/PromptExecutionService not evaluated'}
    save(dest/'summary.json',report);return report

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--benchmark',choices=['androidworld','androidcontrol','both'],default='both');parser.add_argument('--output',type=pathlib.Path,required=True);args=parser.parse_args()
    config=json.loads((ROOT/'config/gemma-benchmark-baseline.json').read_text());args.output.mkdir(parents=True,exist_ok=True)
    frozen=args.output/'evaluation-config.json'
    if frozen.exists() and json.loads(frozen.read_text())!=config:raise RuntimeError('Refusing changed evaluation settings in an existing run')
    save(frozen,config)
    if args.benchmark in ('androidworld','both'):androidworld(args.output,config)
    if args.benchmark in ('androidcontrol','both'):androidcontrol(args.output,config)

if __name__=='__main__':main()
