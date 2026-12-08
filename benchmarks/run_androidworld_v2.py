"""Frozen same-Gemma AndroidWorld rerun with repaired host observation/control."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,copy,hashlib,json,pathlib,socket,time,traceback,uuid
from androidworld_policy import POLICY,signature
from androidworld_runtime import FreshObserver,Executor,Progress,app_catalog,rebind,node_for
from run_gemma_benchmarks import save

ROOT=pathlib.Path(__file__).resolve().parents[1]

def infer(request):
    request={**request,'id':uuid.uuid4().hex,'policy':POLICY};began=time.monotonic()
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(180);stream.connect(str(ROOT/'benchmarks/runtime/gemma.sock'))
        stream.sendall(json.dumps(request,ensure_ascii=False).encode()+b'\n');reply=json.loads(stream.makefile('rb').readline(2*1024*1024))
    if reply.get('id')!=request['id']:raise RuntimeError('Response id mismatch')
    if reply.get('status')=='ok' and reply.get('policy')!=POLICY:raise RuntimeError('Inference server does not support v2 policy')
    reply['host_wall_ms']=round((time.monotonic()-began)*1000,2);return reply

def persist_capture(folder,key,capture):
    obs,pixels,forest=capture;pixels.save(folder/(key+'.png'));save(folder/(key+'.forest.json'),forest);return obs

def run(out,config):
    from absl import flags,logging
    from android_world import registry,suite_utils,episode_runner
    from android_world.agents import base_agent
    from android_world.env import env_launcher,adb_utils
    if not flags.FLAGS.is_parsed():flags.FLAGS(['androidworld_v2'])
    logging.set_verbosity(logging.WARNING)
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb',emulator_setup=False)
    dest=out/'androidworld';dest.mkdir(parents=True,exist_ok=True);rows=[];started=time.monotonic()
    try:
        apps=app_catalog(env);save(out/'installed-apps.json',apps)
        from android_world.env.setup_device import setup
        listing=adb_utils.issue_generic_request(['shell','ls','/data/data/android_world/snapshots'],env.controller).generic.output.decode()
        if not {a.package_name() for a in setup._APPS}<=set(listing.split()):raise RuntimeError('Official snapshots missing')
        available=registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
        cfg=config['androidworld'];suite=suite_utils.create_suite({n:available[n] for n in cfg['tasks']},n_task_combinations=1,seed=cfg['seed'],env=env)
        selection={'seed':cfg['seed'],'tasks':[{'name':t.name,'params':t.params,'goal':t.goal,'step_budget':suite_utils._allocate_step_budget(t.complexity)} for instances in suite.values() for t in instances]}
        baseline=json.loads((ROOT/'artifacts/gemma-baseline-20261130/androidworld/selection.json').read_text())
        if selection!=baseline:raise RuntimeError('Task/seed/goal/budget differs from frozen baseline')
        save(dest/'selection.json',selection)
        class Agent(base_agent.EnvironmentInteractingAgent):
            def __init__(self,folder):
                super().__init__(env,'Gemma-AndroidWorld-v2');self.folder=folder;self.observer=FreshObserver(env);self.executor=Executor(env,self.observer)
                self.progress=Progress();self.history=[];self.count=0;self.last_reply={};self.termination='budget';self.errors=0
            def step(self,goal):
                key=f'{self.count:03d}';self.count+=1;done=False
                row={'step':self.count-1,'policy':POLICY}
                try:
                    obs=persist_capture(self.folder,key,self.observer.fresh());row['observation']=obs
                    state=self.progress.update(obs,self.history)
                    if obs['consistency']!='STABLE_BRACKETED':
                        row['control_status']='OBSERVATION_RETRY';self.progress.feedback={'error':obs['consistency'],'instruction':'Observation collection is recovering.'}
                        self.errors+=1
                        if self.errors>=3:done=True;self.termination='observation_failure'
                    else:
                        reply=infer({'observation':obs,'goal':goal,'apps':apps,'history':self.history[-5:],
                                     'feedback':self.progress.feedback,'completion_review':self.progress.completion_pending is not None})
                        self.last_reply=reply;row['history']=copy.deepcopy(self.history[-5:]);row['feedback']=copy.deepcopy(self.progress.feedback);row['reply']=reply
                        if reply.get('status')!='ok':
                            row['control_status']='INFERENCE_RETRY';self.errors+=1;self.progress.feedback={'error':'INVALID_DECISION','instruction':'Use one valid action array.'}
                            if self.errors>=3:done=True;self.termination='inference_failure'
                        else:
                            self.errors=0;decision=reply['decision'];action=decision['action']
                            if action=='STOP':done=True;self.termination='model_stop'
                            elif action=='DONE':
                                done=self.progress.complete(state);row['control_status']='COMPLETION_CONFIRMED' if done else 'COMPLETION_REVIEW'
                                if done:self.termination='model_done'
                            elif not self.progress.permit(state,decision):row['control_status']='BLOCKED_REPEAT'
                            else:
                                fresh=persist_capture(self.folder,key+'.preflight',self.observer.fresh());row['preflight_observation']=fresh
                                if fresh['consistency']!='STABLE_BRACKETED':raise ValueError('PREFLIGHT_NOT_STABLE')
                                node=rebind(decision,obs,fresh)
                                # Do not execute a generic viewport gesture on a changed page either.
                                if not decision.get('element_id') and signature(fresh)!=state and action not in ('WAIT','HOME','OPEN_APP'):raise ValueError('PREFLIGHT_STATE_CHANGED')
                                row['executed_action']=self.executor.execute(decision,fresh,node)
                                row['control_status']='EXECUTED';self.progress.previous=signature(fresh);self.progress.completion_pending=None
                                self.history.append({'action':action,'label':decision.get('target_label',decision.get('app',{}).get('name',action)),
                                                     **({'text':decision['text']} if action=='TYPE_TEXT' else {}),**({'direction':decision['direction']} if 'direction' in decision else {})})
                except (ValueError,TimeoutError) as error:
                    row.update(control_status='REOBSERVE',error_type=type(error).__name__,error=str(error))
                    self.progress.feedback={'error':str(error),'instruction':'Screen changed or observation was not ready. Reinspect the new screen before acting.'}
                except Exception as error:
                    row.update(control_status='RUNTIME_ERROR',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc())
                    self.errors+=1
                    if self.errors>=3:done=True;self.termination='runtime_failure'
                save(self.folder/(key+'.json'),row)
                print('ANDROIDWORLD_V2_STEP',self.folder.name,key,row.get('reply',{}).get('decision',row.get('error',row.get('control_status'))),row.get('control_status'),flush=True)
                return base_agent.AgentInteractionResult(done=done,data={'artifact':str(self.folder/(key+'.json'))})
        for name,instances in suite.items():
            task=instances[0];folder=dest/name;folder.mkdir(exist_ok=True);path=folder/'result.json'
            if path.exists():rows.append(json.loads(path.read_text()));continue
            result={'task':name,'goal':task.goal,'params':task.params,'step_budget':suite_utils._allocate_step_budget(task.complexity),'status':'running'}
            began=time.monotonic();agent=Agent(folder)
            try:
                task.initialize_task(env)
                episode=episode_runner.run_episode(task.goal,agent,max_n_steps=result['step_budget'],start_on_home_screen=task.start_on_home_screen)
                # Independent official oracle; never available to the policy or its completion review.
                oracle=float(task.is_successful(env));declared=agent.termination in ('model_done','model_stop')
                result.update(status='completed',episode_terminated=episode.done,agent_done=declared,termination=agent.termination,
                              official_goal_success=oracle,official_agent_success=oracle if declared else 0.,steps=agent.count)
            except Exception as error:result.update(status='error',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc(),steps=agent.count)
            finally:
                if task.initialized:
                    try:task.tear_down(env)
                    except Exception as error:result['cleanup_error']=str(error)
            result['wall_seconds']=round(time.monotonic()-began,2);save(path,result);rows.append(result)
            print('ANDROIDWORLD_V2_RESULT',json.dumps(result,ensure_ascii=False),flush=True)
            save(dest/'summary.json',summary(rows,started,'running'))
    finally:env.close()
    report=summary(rows,started,'completed');save(dest/'summary.json',report);return report

def summary(rows,started,status):
    return {'status':status,'benchmark':'AndroidWorld','policy':POLICY,'task_instances':len(rows),'completed_evaluations':sum(r['status']=='completed' for r in rows),
        'errors':sum(r['status']!='completed' for r in rows),'official_success_sum':sum(r.get('official_agent_success',0) for r in rows),
        'official_goal_success_sum':sum(r.get('official_goal_success',0) for r in rows),'rows':rows,'wall_seconds':round(time.monotonic()-started,2),
        'published_full_suite_score':False,'scope':'host adapter/control changes; same Gemma weights and runtime settings; product Bridge not exercised'}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=pathlib.Path,required=True);args=parser.parse_args()
    config=json.loads((ROOT/'config/gemma-benchmark-baseline.json').read_text());config.update(version=2,run_id=args.output.name,policy=POLICY)
    config['supported_actions']=['OPEN_APP','CLICK','LONG_PRESS','TYPE_TEXT','SET_PROGRESS','SCROLL','SWIPE','BACK','HOME','ENTER','WAIT','DONE','STOP']
    config['changes']={'observations':'fresh forest queue barriers + geometry/pixel stability + preflight target validation',
                       'loop':'bounded observation/inference recovery, repetition blocking, fresh completion review',
                       'policy':'versioned host action contract; explicit app/window ownership; keyboard keys excluded; token-budgeted context',
                       'comparison':'same 12 cases after known-failure engineering; development comparison, not unseen held-out estimate'}
    args.output.mkdir(parents=True,exist_ok=True);frozen=args.output/'evaluation-config.json'
    if frozen.exists() and json.loads(frozen.read_text())!=config:raise RuntimeError('Run config changed')
    save(frozen,config)
    provenance=args.output/'provenance';provenance.mkdir(exist_ok=True)
    for name in ('run_androidworld_v2.py','androidworld_runtime.py','androidworld_policy.py','serve_gemma_nvidia.py'):
        source=ROOT/'benchmarks'/name;dest=provenance/name
        if dest.exists() and dest.read_bytes()!=source.read_bytes():raise RuntimeError('Code changed in existing run: '+name)
        dest.write_bytes(source.read_bytes())
    run(args.output,config)

if __name__=='__main__':main()
