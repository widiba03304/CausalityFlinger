"""Freeze ALL AndroidWorld templates and ALL official AndroidControl test cases."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import collections,hashlib,json,pickle,dataclasses,datetime,enum,copy,shutil
from androidcontrol_tools import DATA,records,decoded_steps
from androidworld_policy import observe
from androidworld_policy_v3 import decorate
from run_gemma_benchmarks import save
ROOT=pathlib.Path(__file__).resolve().parents[1]

class CaptureFactory:
    """Delegate official generation, saving constructor inputs BEFORE mutation."""
    def __init__(self,name,task_type,captured):self.name=name;self.task_type=task_type;self.captured=captured
    def __getattr__(self,name):return getattr(self.task_type,name)
    def __call__(self,params):
        self.captured[self.name]=copy.deepcopy(params)
        return self.task_type(params)

def main():
    from absl import flags,logging
    from android_world import registry,suite_utils
    from android_world.env import env_launcher
    if not flags.FLAGS.is_parsed():flags.FLAGS(['prepare_full_matrix'])
    logging.set_verbosity(logging.WARNING)
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());out=pathlib.Path(config['storage']);data=out/'common';data.mkdir(exist_ok=True)
    ready=data/'ready.json'
    if ready.exists():print('Frozen full dataset already exists',flush=True);return
    if config.get('prepared_common') and config.get('vision',{}).get('required'):
        from prepare_vision_common import main as prepare_vision
        prepare_vision();return
    if config.get('prepared_common'):
        source=pathlib.Path(config['prepared_common']);world=json.loads((source/'androidworld-selection.json').read_text());control=json.loads((source/'androidcontrol-selection.json').read_text())
        if len(world['tasks'])!=116 or world.get('constructor_roundtrip_validated')!=116 or control['episodes']!=1543 or control['steps_per_level']!=8444:raise RuntimeError('Source is not the validated entire benchmark')
        for name in ('androidworld-selection.json','androidworld-params.pkl','androidcontrol-selection.json','androidcontrol-features.jsonl','androidcontrol-labels.jsonl','screenshots'):(data/name).symlink_to(source/name)
        save(ready,{'status':'ready','androidworld_tasks':116,'androidcontrol_episodes':1543,'androidcontrol_steps_per_level':8444,'reused_immutable_common':str(source),'image_paths_preserved':True,'no_predictions_reused':True});print(json.dumps(json.loads(ready.read_text())),flush=True);return
    available=registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
    if len(available)!=config['androidworld']['expected_task_count']:raise RuntimeError('Unexpected full registry size; refusing subset')
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb',emulator_setup=False)
    try:
        captured={};factories={name:CaptureFactory(name,task,captured) for name,task in sorted(available.items())}
        suite=suite_utils.create_suite(factories,n_task_combinations=1,seed=30,env=env)
        world={'seed':30,'scope':'all_registered_tasks','tasks':[{'name':t.name,'params':t.params,'goal':t.goal,'step_budget':suite_utils._allocate_step_budget(t.complexity)} for instances in suite.values() for t in instances]}
        def public(value):
            if dataclasses.is_dataclass(value):return dataclasses.asdict(value)
            if isinstance(value,(datetime.date,datetime.datetime)):return value.isoformat()
            if isinstance(value,enum.Enum):return value.value
            if isinstance(value,set):return sorted(value)
            if hasattr(value,'__dict__'):return vars(value)
            return str(value)
        # The full suite contains native Expense/Recipe objects. Preserve their
        # exact types in a trusted local pickle; JSON is only the readable manifest.
        payload=pickle.dumps(captured,protocol=pickle.HIGHEST_PROTOCOL);(data/'androidworld-params.pkl').write_bytes(payload)
        restored=pickle.loads(payload)
        for name,params in restored.items():
            task=available[name](copy.deepcopy(params))
            if task.goal!=suite[name][0].goal:raise RuntimeError('Reconstructed task goal differs: '+name)
            if hasattr(suite[name][0],'img') and task.img.tobytes()!=suite[name][0].img.tobytes():raise RuntimeError('Reconstructed task image differs: '+name)
        world['native_params_sha256']=hashlib.sha256(payload).hexdigest();world['constructor_roundtrip_validated']=len(restored)
        save(data/'androidworld-selection.json',json.loads(json.dumps(world,default=public)))
    finally:env.close()
    reuse=config['androidcontrol'].get('prepared_cache')
    if reuse:
        source=pathlib.Path(reuse);manifest=json.loads((source/'androidcontrol-selection.json').read_text())
        if manifest['episodes']!=1543 or manifest['shards']!=20:raise RuntimeError('Cannot reuse partial dataset cache')
        for name in ('androidcontrol-features.jsonl','androidcontrol-labels.jsonl','screenshots'):(data/name).symlink_to(source/name)
        shutil.copyfile(source/'androidcontrol-selection.json',data/'androidcontrol-selection.json')
        save(ready,{'status':'ready','androidworld_tasks':len(available),'androidworld_constructor_roundtrips':len(restored),'androidcontrol_episodes':1543,'androidcontrol_steps_per_level':manifest['steps_per_level'],'reused_only_immutable_dataset_features_from':str(source)})
        print(json.dumps(json.loads(ready.read_text())),flush=True);return
    expected=set(map(int,json.loads((DATA/'splits.json').read_text())['test']));seen=set();count=0;actions=collections.Counter()
    screenshots=data/'screenshots';screenshots.mkdir(exist_ok=True)
    features=data/'androidcontrol-features.jsonl';labels=data/'androidcontrol-labels.jsonl'
    with features.with_suffix('.part').open('w') as f,labels.with_suffix('.part').open('w') as g:
        for episode_id,fields in records('test',None,require_all_shards=True):
            if episode_id in seen:raise RuntimeError('Duplicate episode '+str(episode_id))
            seen.add(episode_id);low=[v.decode('utf8') for v in fields['step_instructions'].bytes_list.value]
            for row,png in decoded_steps(episode_id,fields,'high'):
                step=row['step'];forest=row['accessibility_forest'];obs=decorate(observe(forest,row['screen_width'],row['screen_height'],f'{episode_id}/{step}'),forest)
                image=screenshots/str(episode_id)/f'{step:03d}.png';image.parent.mkdir(exist_ok=True);image.write_bytes(png)
                entry={'episode_id':episode_id,'step':step,'goal':row['instruction'],'low_instruction':low[step],'history':row['previous_actions'][-8:],'observation':obs,'screenshot':str(image)}
                f.write(json.dumps(entry,ensure_ascii=False,separators=(',',':'))+'\n')
                g.write(json.dumps({'episode_id':episode_id,'step':step,'reference':row['expected_action']},ensure_ascii=False)+'\n')
                actions[row['expected_action']['action_type']]+=1;count+=1
            if len(seen)%50==0:print('FULL_DATASET',len(seen),'/',len(expected),'episodes;',count,'steps',flush=True)
    if seen!=expected:raise RuntimeError('Missing or extra test episodes: '+str(sorted(seen^expected)))
    features.with_suffix('.part').replace(features);labels.with_suffix('.part').replace(labels)
    save(data/'androidcontrol-selection.json',{'scope':'entire_official_test_split','episodes':len(seen),'episode_ids':sorted(seen),'steps_per_level':count,'levels':['high','low'],'shards':20,'reference_action_counts':dict(actions),'features_sha256':hashlib.file_digest(features.open('rb'),'sha256').hexdigest(),'labels_sha256':hashlib.file_digest(labels.open('rb'),'sha256').hexdigest(),'source_split_sha256':hashlib.sha256((DATA/'splits.json').read_bytes()).hexdigest(),'no_sampling':True,'history':'ground_truth_teacher_forced_last_8'})
    save(ready,{'status':'ready','androidworld_tasks':len(available),'androidcontrol_episodes':len(seen),'androidcontrol_steps_per_level':count});print(json.dumps(json.loads(ready.read_text())),flush=True)
if __name__=='__main__':main()
