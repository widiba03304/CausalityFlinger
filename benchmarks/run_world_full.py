"""All 116 AndroidWorld tasks with model-driven termination."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,copy,hashlib,json,pickle,time,traceback,fcntl,os,shutil
from matrix_client import infer,BackendUnavailable
from androidworld_runtime import FreshObserver,rebind,app_catalog,frame_delta
from androidworld_policy import signature
from androidworld_policy_v3 import decorate,target_state
from agent_core import VERSION as AGENT_CORE_VERSION, call as core_call, sample_screen, screen_changed
from run_gemma_benchmarks import save
from world_parallel import claim,summarize
ROOT=pathlib.Path(__file__).resolve().parents[1]


class NoModelInference(RuntimeError):
    """The episode ended before a model response could be evaluated."""


class NativeActor:
    """Own history and captures; no oracle, requirement extractor or completion model."""
    def __init__(self,env,model,folder,apps, *, screenshot_fallback=True, answer_terminal=True, require_image=True,
                 shared_policy=True, profile='androidworld'):
        self.env=env;self.model=model;self.folder=folder;folder.mkdir(exist_ok=True);self.apps=apps;self.observer=FreshObserver(env, screenshot_fallback=screenshot_fallback);self.history=[];self.feedback={};self.count=0;self.termination='budget'
        self.answer_terminal = answer_terminal
        self.require_image = require_image
        self.model_calls = 0
        self.shared_policy = shared_policy
        self.profile = profile
        self.previous_action_observation = None
    def capture(self,key, *, screenshot_only=False):
        if screenshot_only:
            capture = self.observer.screenshot_observation('VISUAL_PREFLIGHT')
        else:
            capture = self.observer.fresh() if self.require_image else self.observer.fresh_text()
        obs,pixels,forest=capture;obs=decorate(obs,forest)
        if self.shared_policy:
            obs['visual_samples'] = sample_screen(pixels)
        pixels.save(self.folder/(key+'.png'));save(self.folder/(key+'.forest.json'),forest);return obs

    def check_visual_preflight(self, key):
        from PIL import Image

        with Image.open(self.folder / (key + '.png')) as before, Image.open(
                self.folder / (key + '.preflight.png')) as after:
            if before.size != after.size or frame_delta(before, after, include_system_bars=True) >= .015:
                raise ValueError('PREFLIGHT_SCREEN_CHANGED')

    def reset(self, go_home=False):
        from unittest.mock import patch
        from android_env.proto.a11y.android_accessibility_forest_pb2 import AndroidAccessibilityForest

        # The official loop discards reset's observation. Let the first model
        # step capture its own tree or screenshot, without a blocking tree RPC.
        with patch.object(self.env.controller, 'get_a11y_forest', AndroidAccessibilityForest):
            self.env.reset(go_home=go_home)

    def step(self,goal, *, max_steps=None):
        from android_world.env import json_action,actuation,representation_utils
        from google.protobuf.json_format import MessageToDict
        key=f'{self.count:03d}';self.count+=1;row={'step':self.count-1,'history':copy.deepcopy(self.history[-8:]),'completion_model_calls':0};done=False
        try:
            obs=self.capture(key);row['observation']=obs
            visual = obs['consistency'] == 'SCREENSHOT_ONLY'
            if not visual and obs['consistency']!='STABLE_BRACKETED':raise ValueError('OBSERVATION_NOT_READY')
            feedback = dict(self.feedback)
            if self.shared_policy:
                feedback['agent_core'] = AGENT_CORE_VERSION
                feedback['agent_profile'] = self.profile
                if self.previous_action_observation is not None:
                    changed = screen_changed(self.previous_action_observation, obs)
                    if changed is not None:
                        row['previous_visible_content_changed'] = changed
                        self.history[-1]['visible_content_changed'] = changed
                        feedback['previous_visible_content_changed'] = changed
                    self.previous_action_observation = None
            if visual:
                if self.require_image:
                    feedback.update(observation_mode='screenshot_only', use_screen_coordinates=True)
                else:
                    feedback.update(observation_mode='no_accessibility_data', use_screen_coordinates=False)
            if self.answer_terminal:
                feedback['current_completion_rule'] = ('Submitting final answer text via answer ends the episode immediately. '
                                                       'For tasks with no answer text, use status complete when done.')
            reply=infer(self.model,obs,goal,self.history,self.apps,feedback,screenshot=self.folder/(key+'.png'));row['reply']=reply
            if self.require_image and reply.get('image_input',{}).get('count')!=1:raise ValueError('VISION_IMAGE_ATTACHMENT_MISSING')
            if 'raw_response' in reply:
                self.model_calls += 1
            if reply['status']!='ok':raise ValueError(reply.get('error','Invalid model action'))
            if self.shared_policy and reply.get('agent_core') != AGENT_CORE_VERSION:
                raise BackendUnavailable('Inference adapter is missing the shared AndroidWorld policy; restart the adapter for this run')
            action=reply['action'];row['model_action']=action
            termination = action.get('_termination','') if self.shared_policy else (
                'model_'+action['goal_status'] if action['action_type']=='status' else
                'model_answer' if action['action_type']=='answer' and self.answer_terminal else '')
            if action['action_type']=='status' and termination:
                done=True;self.termination=termination;row['control_status']='MODEL_TERMINATED'
            else:
                native={k:v for k,v in action.items() if not k.startswith('_')};target=None;fresh=obs
                if action['action_type'] not in ('answer','wait'):
                    if visual and not self.require_image and action['action_type'] not in ('navigate_back','navigate_home','open_app'):
                        raise ValueError('NO_ACCESSIBILITY_FOR_GROUNDED_ACTION')
                    fresh = self.capture(key+'.preflight', screenshot_only=True) if visual else self.capture(key+'.preflight')
                    row['preflight_observation']=fresh
                    uid=action.get('_element_id')
                    if fresh['consistency'] == 'SCREENSHOT_ONLY':
                        if uid or action.get('index') is not None:
                            raise ValueError('PREFLIGHT_ACCESSIBILITY_REQUIRED_FOR_INDEX')
                        if action['action_type'] not in ('navigate_back','navigate_home','open_app'):
                            self.check_visual_preflight(key)
                    else:
                        if fresh['consistency']!='STABLE_BRACKETED':raise ValueError('PREFLIGHT_NOT_READY')
                        if obs['context']['modal']!=fresh['context']['modal']:raise ValueError('PREFLIGHT_MODAL_CHANGED')
                    if uid:
                        mapped={'click':'CLICK','long_press':'LONG_PRESS','double_tap':'CLICK','input_text':'TYPE_TEXT'}.get(action['action_type'],'SCROLL')
                        target=(core_call('rebind',before=obs,after=fresh,id=uid) if self.shared_policy else
                                rebind({'action':mapped,'element_id':uid},obs,fresh,allow_clock_updates=True))
                        before=next(e for e in obs['elements'] if e['element_id']==uid)
                        if target_state(before,obs)!=target_state(target,fresh):raise ValueError('PREFLIGHT_CONTROL_STATE_CHANGED')
                    elif fresh['consistency'] == 'STABLE_BRACKETED' and action['action_type'] not in ('navigate_back','navigate_home','open_app') and signature(obs)!=signature(fresh):raise ValueError('PREFLIGHT_VIEWPORT_CHANGED')
                    if uid and action['action_type']!='scroll' and (not self.shared_policy or action['action_type']!='swipe'):
                        native.pop('index',None);native.update(x=(target['left']+target['right'])//2,y=(target['top']+target['bottom'])//2)
                converted=json_action.JSONAction(**native);commands=[]
                class ControllerProxy:
                    def __getattr__(proxy,name):return getattr(self.env.controller,name)
                    def execute_adb_call(proxy,request,*args,**kw):
                        response=self.env.controller.execute_adb_call(request,*args,**kw)
                        commands.append({'request':MessageToDict(request,preserving_proto_field_name=True),'status':int(response.status)})
                        return response
                if converted.action_type=='answer':
                    self.env.execute_action(converted)
                    if termination:
                        done=True;self.termination=termination
                elif self.shared_policy and action['action_type'] in ('scroll','swipe'):
                    direction=action['direction']
                    if action['action_type']=='swipe':
                        direction={'up':'down','down':'up','left':'right','right':'left'}[direction]
                    box=target or {'left':0,'top':0,'right':obs['width'],'bottom':obs['height']}
                    points=core_call('scroll_gesture',**{k:box[k] for k in ('left','top','right','bottom')},
                                     width=obs['width'],height=obs['height'],direction=direction)
                    from android_world.env import adb_utils
                    response=adb_utils.issue_generic_request(['shell','input','swipe',*(str(round(p)) for p in points),'420'],ControllerProxy())
                    adb_utils.check_ok(response)
                else:
                    controls=[]
                    if target and converted.action_type=='scroll':
                        box=representation_utils.BoundingBox(x_min=target['left'],x_max=target['right'],y_min=target['top'],y_max=target['bottom'])
                        controls=[None,representation_utils.UIElement(bbox_pixels=box)];converted.index=1
                    actuation.execute_adb_action(converted,controls,(obs['width'],obs['height']),ControllerProxy())
                self.observer.last_action_end=time.monotonic();row.update(control_status='ANSWER_TERMINATED' if done else 'EXECUTED',executed_action=native,device_calls=commands)
                self.feedback={};self.history.append(action.get('_history',native) if self.shared_policy else native)
                if self.shared_policy and not done:
                    self.previous_action_observation = fresh
        except BackendUnavailable:raise
        except Exception as error:
            row.update(control_status='REOBSERVE',error_type=type(error).__name__,error=str(error),traceback=traceback.format_exc())
            self.feedback={'previous_action_executed':False,'error':str(error)};self.history.append({'action_type':'rejected','error':str(error)})
        save(self.folder/(key+'.json'),row);print('WORLD_FULL_STEP',self.model,self.folder.name,key,row['control_status'],row.get('model_action',row.get('error')),flush=True)
        if max_steps is not None and self.count >= max_steps and not self.model_calls:
            raise NoModelInference(f'No model response after {self.count} steps. Last error: {row.get("error", "unknown")}')
        return done,row

def main():
    from absl import flags,logging
    from android_world.agents import base_agent
    from android_world import episode_runner,registry
    from android_world.env import env_launcher
    if not flags.FLAGS.is_parsed():flags.FLAGS(['world_full'])
    logging.set_verbosity(logging.WARNING)
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True);args=parser.parse_args()
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());base=pathlib.Path(config['storage']);out=base/args.model_id/'androidworld';out.mkdir(exist_ok=True)
    slot=os.environ.get('CAUSALITY_WORLD_SLOT','0')
    if slot not in ('0','1','2','3'):raise ValueError('Invalid isolated emulator slot')
    lock=(ROOT/f'benchmarks/runtime/full-world-slot-{slot}.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX)
    def worker_state(stage,task=None):save(out/'workers'/(slot+'.json'),{'pid':os.getpid(),'benchmark':'androidworld','model':args.model_id,'slot':int(slot),'stage':stage,'task':task,'updated_epoch':time.time()})
    worker_state('starting')
    manifest=json.loads((base/'common/androidworld-selection.json').read_text());blob=(base/'common/androidworld-params.pkl').read_bytes()
    if hashlib.sha256(blob).hexdigest()!=manifest['native_params_sha256']:raise RuntimeError('Frozen parameter hash mismatch')
    params=pickle.loads(blob)  # Trusted local preparation output, never a downloaded pickle.
    available=registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
    suite={name:[available[name](copy.deepcopy(value))] for name,value in params.items()}
    if len(suite)!=116 or set(suite)!=set(available):raise RuntimeError('Refusing partial registry')
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb',emulator_setup=False)
    def report():return summarize(out,list(suite),config)
    try:
        apps=app_catalog(env)
        class Agent(base_agent.EnvironmentInteractingAgent):
            def __init__(self,actor):super().__init__(env,args.model_id,transition_pause=None);self.actor=actor
            def reset(self,go_home=False):self.actor.reset(go_home)
            def step(self,goal):
                done,row=self.actor.step(goal,max_steps=self._max_steps);return base_agent.AgentInteractionResult(done=done,data={'control_status':row['control_status']})
        for name,instances in suite.items():
            with claim(out,name) as owned:
                if not owned:continue
                worker_state('running',name)
                task=instances[0];folder=out/name;folder.mkdir(exist_ok=True);path=folder/'result.json'
                if any(folder.iterdir()):
                    old=out/'interrupted-attempts'/f'{name}-{time.time_ns()}';old.parent.mkdir(exist_ok=True);folder.rename(old);folder.mkdir()
                actor=NativeActor(env,args.model_id,folder,apps);budget=next(t['step_budget'] for t in manifest['tasks'] if t['name']==name)
                result={'task':name,'goal':task.goal,'step_budget':budget,'emulator_slot':int(slot)};began=time.monotonic()
                try:
                    task.set_device_time(env);task.initialize_task(env)
                    episode=episode_runner.run_episode(task.goal,Agent(actor),max_n_steps=budget,start_on_home_screen=task.start_on_home_screen)
                    oracle=float(task.is_successful(env));result.update(status='completed',agent_done=episode.done,termination=actor.termination,official_goal_success=oracle,official_agent_success=oracle if episode.done else 0.,steps=actor.count)
                except BackendUnavailable:raise
                except Exception as error:result.update(status='error',error=str(error),error_type=type(error).__name__,traceback=traceback.format_exc(),steps=actor.count)
                finally:
                    if task.initialized:
                        try:task.tear_down(env)
                        except Exception as error:result['cleanup_error']=str(error)
                result['model_calls']=actor.model_calls
                result['wall_seconds']=round(time.monotonic()-began,2);save(path,result);report();print('WORLD_FULL_RESULT',args.model_id,name,result,flush=True)
        worker_state('completed');report()
    finally:env.close()
if __name__=='__main__':main()
