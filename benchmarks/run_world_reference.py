"""Run all fixed tasks through upstream suite_utils.run and process_episodes."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,copy,fcntl,hashlib,json,math,os,pickle,time
from run_world_full import NativeActor
from androidworld_runtime import app_catalog
from recover_world_transport import ensure_reference_network
from world_parallel import claim,save
ROOT=pathlib.Path(__file__).resolve().parents[1]

def clean(value):
    if isinstance(value,dict):return {str(k):clean(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [clean(x) for x in value]
    if hasattr(value,'item'):return clean(value.item())
    if isinstance(value,float) and not math.isfinite(value):return None
    if isinstance(value,(str,int,float,bool)) or value is None:return value
    return str(value)

def aggregate(out,names):
    from android_world import suite_utils
    with (out/'summary.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        rows=[json.loads((out/name/'official-metadata.json').read_text()) for name in names if (out/name/'official-metadata.json').exists()]
        if not rows:return
        table=suite_utils.process_episodes(rows,print_summary=False);valid=int(table['num_complete_trials'].sum());errors=int(table['num_fail_trials'].sum());rate=table['mean_success_rate'].mean()
        records=json.loads(table.reset_index().to_json(orient='records'));save(out/'official-per-task.json',records)
        save(out/'summary.json',{'status':'completed' if len(rows)==116 and not errors else 'completed_with_errors' if len(rows)==116 else 'running','expected_tasks':116,'attempted_tasks':len(rows),'valid_official_trials':valid,'evaluator_errors':errors,'official_success_rate':None if not math.isfinite(rate) else float(rate),'official_success_sum':sum(r.get('is_successful') or 0 for r in rows),'fully_successful_tasks':sum(r.get('is_successful')==1 for r in rows),'metric':'unmodified upstream suite_utils.run and process_episodes','exception_policy':'upstream NaN/exclusion; errors reported separately; full valid coverage required','rows':rows,'workers':[json.loads(f.read_text()) for f in sorted((out/'workers').glob('*.json'))]})

def main():
    from absl import flags,logging
    from android_world import suite_utils,checkpointer,registry
    from android_world.agents import base_agent
    from android_world.env import env_launcher
    if not flags.FLAGS.is_parsed():flags.FLAGS(['world_reference'])
    logging.set_verbosity(logging.WARNING)
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True)
    parser.add_argument('--screenshot-fallback', action='store_true',
                        help='Write to the separate screenshot fallback results directory.')
    parser.add_argument('--legacy-policy',action='store_true',help='Use the archived reference matrix policy and its results path.')
    parser.add_argument('--profile',choices=('androidworld','causalityflinger'),default='androidworld')
    parser.add_argument('--output',type=pathlib.Path,help='Override the results root for a new evaluation.')
    args=parser.parse_args()
    config=json.loads((ROOT/'config/gui-benchmark-standard.json').read_text());base=pathlib.Path(config['storage'])
    if args.output is not None:results=args.output
    elif args.legacy_policy:results=base.parent/'reference-world-screenshot-fallback' if args.screenshot_fallback else base
    else:results=base.parent/('androidworld-shared-agent-core-v1' if args.profile=='androidworld' else 'androidworld-causalityflinger-core-v1')
    if not args.legacy_policy and results.resolve()==base.resolve():parser.error('Use a new results directory for the shared policy')
    out=results/args.model_id/'androidworld';out.mkdir(parents=True,exist_ok=True)
    slot=os.environ.get('CAUSALITY_WORLD_SLOT','0')
    if slot not in ('0','1','2','3'):raise ValueError('Invalid isolated emulator slot')
    device_lock=(ROOT/f'benchmarks/runtime/full-world-slot-{slot}.lock').open('a');fcntl.flock(device_lock,fcntl.LOCK_EX)
    def state(stage,task=None):save(out/'workers'/(slot+'.json'),{'slot':int(slot),'stage':stage,'task':task,'model':args.model_id,'pid':os.getpid(),'updated_epoch':time.time()})
    state('starting');manifest=json.loads((base/'common/androidworld-selection.json').read_text());blob=(base/'common/androidworld-params.pkl').read_bytes()
    if hashlib.sha256(blob).hexdigest()!=manifest['native_params_sha256']:raise RuntimeError('Fixed official task params changed')
    params=pickle.loads(blob);available=registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
    if len(params)!=116 or set(params)!=set(available):raise RuntimeError('Refusing partial official suite')
    ensure_reference_network()
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb',emulator_setup=False)
    try:
        apps=app_catalog(env)
        class Agent(base_agent.EnvironmentInteractingAgent):
            def __init__(self,actor):super().__init__(env,args.model_id,transition_pause=None);self.actor=actor
            def reset(self,go_home=False):self.actor.reset(go_home)
            def step(self,goal):
                done,row=self.actor.step(goal,max_steps=self._max_steps);return base_agent.AgentInteractionResult(done=done,data={'control_status':row['control_status']})
        for name,value in params.items():
            with claim(out,name) as owned:
                if not owned:continue
                state('running',name)
                ensure_reference_network()
                task=available[name](copy.deepcopy(value));task.set_device_time(env);folder=out/name;folder.mkdir(exist_ok=True)
                if any(folder.iterdir()):
                    archive=out/'interrupted-attempts'/f'{name}-{time.time_ns()}';archive.parent.mkdir(exist_ok=True);folder.rename(archive);folder.mkdir()
                actor=NativeActor(env,args.model_id,folder,apps,shared_policy=not args.legacy_policy,profile=args.profile);suite=suite_utils.Suite({name:[task]});suite.suite_family=registry.TaskRegistry.ANDROID_WORLD_FAMILY
                cp=checkpointer.IncrementalCheckpointer(str(out/'official-checkpoints'/name))
                episodes=suite_utils.run(suite,Agent(actor),checkpointer=cp,process_episodes_fn=lambda *a,**k:None)
                if len(episodes)!=1:raise RuntimeError('Unexpected official episode count')
                metadata=clean(episodes[0]);metadata['emulator_slot']=int(slot);metadata['model_calls']=actor.model_calls;save(folder/'official-metadata.json',metadata)
                save(folder/'result.json',{'task':name,'status':'error' if metadata.get('exception_info') else 'completed','official_agent_success':metadata.get('is_successful'),'model_calls':actor.model_calls,'steps':metadata.get('episode_length',actor.count),'emulator_slot':int(slot),'official_metadata_file':'official-metadata.json'})
                aggregate(out,list(params));print('REFERENCE_WORLD',args.model_id,name,metadata.get('is_successful'),flush=True)
        state('completed');aggregate(out,list(params))
    finally:env.close()
if __name__=='__main__':main()
