"""Same-Gemma fixed-case development evaluation with explicit actor/verifier/recovery."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,copy,hashlib,json,pathlib,socket,time,traceback,uuid
from androidworld_policy_v3 import POLICY,decorate,target_state
from androidworld_control_v3 import Controller,app_state
from androidworld_runtime import FreshObserver,Executor,app_catalog,rebind
from androidworld_policy import signature,fingerprint
from run_androidworld_v2 import persist_capture,summary
from run_gemma_benchmarks import save

ROOT=pathlib.Path(__file__).resolve().parents[1]

def infer(request):
    request={**request,'policy':POLICY,'id':uuid.uuid4().hex};started=time.monotonic()
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(180);stream.connect(str(ROOT/'benchmarks/runtime/gemma.sock'))
        stream.sendall(json.dumps(request,ensure_ascii=False).encode()+b'\n');reply=json.loads(stream.makefile('rb').readline(2*1024*1024))
    if reply.get('id')!=request['id']:raise RuntimeError('Response id mismatch')
    if reply.get('status')=='ok' and reply.get('policy')!=POLICY:raise RuntimeError('Wrong policy server')
    reply['host_wall_ms']=round((time.monotonic()-started)*1000,2);return reply

class LiveAgent:
    """Usable by both synthetic model fixtures and the official episode wrapper."""
    def __init__(self,env,folder,apps):
        self.env=env;self.folder=folder;self.folder.mkdir(parents=True,exist_ok=True);self.apps=apps
        self.observer=FreshObserver(env);self.executor=Executor(env,self.observer);self.control=Controller();self.count=0;self.errors=0;self.termination='budget';self.requirements=None;self.last_preflight=None
    def capture(self,key):
        obs,pixels,forest=self.observer.fresh();obs=decorate(obs,forest,self.control.task_app,self.control.pending_edits)
        persist_capture(self.folder,key,(obs,pixels,forest));return obs
    def request(self,obs,goal,state,phase):
        return infer({'phase':phase,'observation':obs,'goal':goal,'apps':self.apps,'history':self.control.history[-5:],
            'task_app_name':self.control.opened_app,'feedback':self.control.feedback,'blocked_actions':self.control.blocked(state),'required_literals':self.requirements or []})
    def execute(self,decision,obs,key,state,automatic=False):
        fresh=self.capture(key+'.preflight')
        self.last_preflight=fresh
        if fresh['consistency']!='STABLE_BRACKETED':raise ValueError('PREFLIGHT_NOT_STABLE')
        # Never execute a plan through a new modal or a changing viewport.
        if fresh['context'].get('modal')!=obs['context'].get('modal'):raise ValueError('PREFLIGHT_MODAL_CHANGED')
        node=rebind(decision,obs,fresh,allow_clock_updates=True)
        original=next((e for e in obs['elements'] if e['element_id']==decision.get('element_id')),None)
        if original and target_state(original,obs)!=target_state(node,fresh):raise ValueError('PREFLIGHT_CONTROL_STATE_CHANGED')
        if not decision.get('element_id') and app_state(fresh)!=state and decision['action'] not in ('WAIT','BACK','HOME','OPEN_APP'):raise ValueError('PREFLIGHT_STATE_CHANGED')
        result=self.executor.execute(decision,fresh,node)
        if original and fingerprint(original,obs)!=fingerprint(node,fresh):
            result['clock_label_update']={'before':original['text'],'after':node['text'],'resource_id':node['resource_id']}
        rebound={**decision,'element_id':node['element_id']} if node else decision
        self.control.record(rebound,fresh,app_state(fresh),automatic)
        return result,fresh
    def step(self,goal):
        key=f'{self.count:03d}';self.count+=1;row={'step':self.count-1,'policy':POLICY};done=False;decision=None;obs=None;state=None;self.last_preflight=None
        try:
            obs=self.capture(key);row['observation']=obs;state=self.control.observe(obs)
            row['history']=copy.deepcopy(self.control.history[-5:]);row['feedback']=copy.deepcopy(self.control.feedback)
            if obs['consistency']!='STABLE_BRACKETED':raise TimeoutError('OBSERVATION_NOT_READY')
            if self.requirements is None:
                requirements=self.request(obs,goal,state,'requirements');row['requirements_reply']=requirements
                if requirements.get('status')!='ok':raise ValueError('USER_VALUE_EXTRACTION_FAILED')
                self.requirements=requirements['requirements']['required_literals']
            row['required_literals']=self.requirements
            # Check after actions even if the actor never says DONE. Permission dialogs are unfinished.
            if self.control.should_verify(state) and not obs['context']['permission_prompt']:
                verdict=self.request(obs,goal,state,'verify');row['verification_reply']=verdict
                if verdict.get('status')=='ok':
                    outcome=self.control.verdict(obs,state,verdict['verification'])
                    if outcome=='complete':
                        row['control_status']='VERIFIED_COMPLETE';done=True;self.termination='verified_done';self.errors=0
                    elif outcome=='confirm':
                        row['control_status']='VERIFY_FRESH_CONFIRMATION';row['executed_action']=self.executor.execute({'action':'WAIT'},obs);self.errors=0
                        save(self.folder/(key+'.json'),row);self.log(key,row);return False,row
                else:self.control.feedback={'error':'VERIFIER_FORMAT_ERROR','instruction':'Continue inspecting the UI; no completion was accepted.'}
            if not done:
                recovery=self.control.recovery(state)
                if recovery:
                    decision=recovery;row['controller_decision']=decision;automatic=True
                else:
                    reply=self.request(obs,goal,state,'act');row['reply']=reply;automatic=False
                    if reply.get('status')!='ok':raise ValueError(reply.get('error_code',reply.get('error','ACTOR_FAILED')))
                    decision=reply['decision']
                if decision['action']=='STOP':
                    done=True;self.termination='recovery_exhausted' if automatic else 'model_stop';row['control_status']='STOPPED'
                elif decision['action']=='DONE':
                    # Actor DONE is a proposal; the next step must pass the independent verifier.
                    self.control.last_verified=None;row['control_status']='DONE_NEEDS_VERIFICATION'
                    if self.control.history:self.control.confirmation=None
                    else:self.control.history.append({'action':'DONE_PROPOSAL','label':'Actor proposed completion'})
                elif decision['action']=='TYPE_TEXT' and any(e['element_id']==decision['element_id'] and e['text']==decision['text'] and e['text']!=e['hint'] for e in obs['elements']):
                    self.control.already_set(decision,obs,state);row['control_status']='ALREADY_SET_NO_OP';self.errors=0
                else:
                    executed,fresh=self.execute(decision,obs,key,state,automatic)
                    self.errors=0
                    row.update(executed_action=executed,preflight_observation=fresh,control_status='RECOVERY_EXECUTED' if automatic else 'EXECUTED')
        except (ValueError,TimeoutError) as error:
            self.errors+=1;row.update(control_status='REOBSERVE',error_type=type(error).__name__,error=str(error))
            if self.last_preflight is not None:row['preflight_observation']=self.last_preflight
            if obs is not None and state is not None:self.control.rejected(decision,obs,state,error)
            if self.errors>=3:
                self.control.recovery_requested=True;self.errors=0;row['recovery_scheduled']=True
        except Exception as error:
            self.errors+=1;row.update(control_status='RUNTIME_ERROR',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc())
            if self.errors>=3:done=True;self.termination='runtime_failure'
        save(self.folder/(key+'.json'),row);self.log(key,row);return done,row
    def log(self,key,row):
        print('ANDROIDWORLD_V3_STEP',self.folder.name,key,row.get('controller_decision',row.get('reply',{}).get('decision',row.get('verification_reply',{}).get('verification'))),row.get('control_status'),row.get('error',''),flush=True)

def run(out,config):
    from absl import flags,logging
    from android_world import registry,suite_utils,episode_runner
    from android_world.agents import base_agent
    from android_world.env import env_launcher,adb_utils
    from android_world.env.setup_device import setup
    if not flags.FLAGS.is_parsed():flags.FLAGS(['androidworld_v3'])
    logging.set_verbosity(logging.WARNING)
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb',emulator_setup=False)
    dest=out/'androidworld';dest.mkdir(parents=True,exist_ok=True);rows=[];started=time.monotonic()
    def report(status):
        value=summary(rows,started,status);value['policy']=POLICY
        value['scope']='same Gemma weights; first-token constraints + 96 output tokens + modal/leaf/actor-verifier/recovery changes; development comparison, host adapter only'
        save(dest/'summary.json',value);return value
    try:
        apps=app_catalog(env);save(out/'installed-apps.json',apps)
        listing=adb_utils.issue_generic_request(['shell','ls','/data/data/android_world/snapshots'],env.controller).generic.output.decode()
        if not {a.package_name() for a in setup._APPS}<=set(listing.split()):raise RuntimeError('Official snapshots missing')
        available=registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY);cfg=config['androidworld']
        suite=suite_utils.create_suite({n:available[n] for n in cfg['tasks']},n_task_combinations=1,seed=cfg['seed'],env=env)
        selection={'seed':cfg['seed'],'tasks':[{'name':t.name,'params':t.params,'goal':t.goal,'step_budget':suite_utils._allocate_step_budget(t.complexity)} for ts in suite.values() for t in ts]}
        if selection!=json.loads((ROOT/'artifacts/gemma-baseline-20261130/androidworld/selection.json').read_text()):raise RuntimeError('Different task instances')
        save(dest/'selection.json',selection)
        class Agent(base_agent.EnvironmentInteractingAgent):
            def __init__(self,live):super().__init__(env,'Gemma-v3');self.live=live
            def step(self,goal):
                done,row=self.live.step(goal);return base_agent.AgentInteractionResult(done=done,data={'status':row.get('control_status')})
        for name,instances in suite.items():
            task=instances[0];folder=dest/name;path=folder/'result.json'
            if path.exists():rows.append(json.loads(path.read_text()));continue
            live=LiveAgent(env,folder,apps);result={'task':name,'goal':task.goal,'params':task.params,'step_budget':suite_utils._allocate_step_budget(task.complexity),'status':'running'};began=time.monotonic()
            try:
                task.initialize_task(env);episode=episode_runner.run_episode(task.goal,Agent(live),max_n_steps=result['step_budget'],start_on_home_screen=task.start_on_home_screen)
                oracle=float(task.is_successful(env));declared=episode.done and live.termination in ('verified_done','model_stop','recovery_exhausted')
                result.update(status='completed',episode_terminated=episode.done,agent_done=declared,termination=live.termination,
                    official_goal_success=oracle,official_agent_success=oracle if declared else 0.,steps=live.count)
            except Exception as error:result.update(status='error',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc(),steps=live.count)
            finally:
                if task.initialized:
                    try:task.tear_down(env)
                    except Exception as error:result['cleanup_error']=str(error)
            result['wall_seconds']=round(time.monotonic()-began,2);save(path,result);rows.append(result)
            print('ANDROIDWORLD_V3_RESULT',json.dumps(result,ensure_ascii=False),flush=True);report('running')
    finally:env.close()
    return report('completed')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=pathlib.Path,required=True);args=parser.parse_args()
    config=json.loads((ROOT/'config/gemma-benchmark-baseline.json').read_text());config.update(version=3,run_id=args.output.name,policy=POLICY)
    config['inference'].update(max_output_tokens=96,constrained_decoding='on from first token; one generation; no semantic regeneration')
    config['supported_actions']=['OPEN_APP','CLICK','LONG_PRESS','TYPE_TEXT','SET_PROGRESS','SCROLL','SWIPE','BACK','HOME','ENTER','WAIT','DONE','STOP']
    config['changes']={'modal':'dialog owner distinct from task app; no relaunch through modal','contract':'one JSON object, first-token constraints, strict semantics-preserving single-object normalization',
        'targets':'exclude empty clickable parents; expose editable value separately from hint',
        'loop':'canonical app content excludes IME; already-correct fields are no-ops; failed actions masked; bounded BACK/HOME/STOP recovery',
        'completion':'verification after every action; two fresh positives; unsaved-form and deletion-polarity guards; no oracle input',
        'requirements':'literal candidates grounded in user goal; same Gemma selects literal data; deterministic visible-value mismatch rejection',
        'comparison':'same known 12 development cases; output cap and decoding constraints changed explicitly'}
    config['changes']['preflight']='unique unchanged resource/bounds permits clock-only label updates; rejected actions enter history/masking; three control failures schedule bounded real recovery'
    config['changes']['observed_state']='clickable rows inherit their sole non-clickable checkable child state; selected tabs and available range values retained; state changes reject preflight'
    args.output.mkdir(parents=True,exist_ok=True);frozen=args.output/'evaluation-config.json'
    server=json.loads((args.output/'inference-server.json').read_text())
    if POLICY not in server.get('supported_policies',[]):raise RuntimeError('v3 inference server is not ready')
    for name,digest in server.get('source_hashes',{}).items():
        if hashlib.sha256((ROOT/'benchmarks'/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('Restart inference server after changing policy source: '+name)
    if frozen.exists() and json.loads(frozen.read_text())!=config:raise RuntimeError('Run settings changed')
    save(frozen,config);provenance=args.output/'provenance';provenance.mkdir(exist_ok=True)
    for name in ('androidworld_policy.py','androidworld_runtime.py','androidworld_policy_v3.py','androidworld_control_v3.py','run_androidworld_v3.py','run_androidworld_v2.py','serve_gemma_nvidia.py'):
        source=ROOT/'benchmarks'/name;target=provenance/name
        if target.exists() and target.read_bytes()!=source.read_bytes():raise RuntimeError('Code changed in existing run: '+name)
        target.write_bytes(source.read_bytes())
    run(args.output,config)

if __name__=='__main__':main()
