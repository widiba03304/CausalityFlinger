"""Deterministic validation of repaired host control, separate from model scores."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,json,pathlib,time
from androidworld_policy import build_payload,parse,label
from androidworld_runtime import FreshObserver,Executor,app_catalog,rebind
from run_androidworld_v2 import persist_capture
from run_gemma_benchmarks import save

def main():
    from absl import flags
    from android_world.env import env_launcher,adb_utils
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=pathlib.Path,required=True);args=parser.parse_args()
    if not flags.FLAGS.is_parsed():flags.FLAGS(['world_v2_smoke'])
    folder=args.output;folder.mkdir(parents=True,exist_ok=True);report={'status':'running','kind':'deterministic executor validation, not model evaluation','steps':[]}
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb');observer=FreshObserver(env);executor=Executor(env,observer);apps=app_catalog(env);seq=0
    def capture():
        nonlocal seq
        key=f'{seq:03}';seq+=1;obs=persist_capture(folder,key,observer.fresh());save(folder/(key+'.json'),obs)
        if obs['consistency']!='STABLE_BRACKETED':raise RuntimeError('Observation not ready')
        return obs
    def execute(array,obs):
        payload=build_payload({'observation':obs,'goal':'executor validation','apps':apps});decision=parse(json.dumps(array),payload)
        fresh=capture();node=rebind(decision,obs,fresh);result=executor.execute(decision,fresh,node)
        report['steps'].append({'decision':decision,'input_result':result});print('SMOKE',array,flush=True)
        return capture()
    try:
        obs=capture();settings=next(a for a in apps if a['name']=='settings')
        obs=execute(['OPEN_APP',settings['id']],obs)
        assert obs['package_name']=='com.android.settings',obs['package_name']
        obs=execute(['SCROLL','DOWN','s0'],obs);obs=execute(['SCROLL','UP','s0'],obs)
        p=build_payload({'observation':obs,'goal':'executor validation','apps':apps})
        target=next(t for t in p['targets'] if t['label'].startswith('Sound & vibration'))
        obs=execute(['CLICK',target['id']],obs)
        assert any(e['text']=='Sound & vibration' for e in obs['elements']), 'Wrong menu after scrolling'
        p=build_payload({'observation':obs,'goal':'executor validation','apps':apps})
        slider=next(t for t in p['targets'] if t.get('slider'))
        obs=execute(['SET_PROGRESS',slider['id'],.5],obs)
        report['slider_after_capture']=f'{seq-1:03}.png'
        volume=adb_utils.issue_generic_request(['shell','cmd','media_session','volume','--stream','3','--get'],env.controller).generic.output.decode()
        report['slider_value_check']=volume
        import re
        matched=re.search(r'volume is (\d+) in range \[(\d+)\.\.(\d+)\]',volume)
        if not matched:raise RuntimeError('Could not verify actual media volume: '+volume)
        current,minimum,maximum=map(int,matched.groups())
        if abs(current-(minimum+maximum)*.5)>1:raise RuntimeError('Slider did not reach requested 50%: '+volume)
        obs=execute(['BACK'],obs)
        p=build_payload({'observation':obs,'goal':'executor validation','apps':apps})
        target=next(t for t in p['targets'] if 'Search' in t['label'])
        obs=execute(['CLICK',target['id']],obs)
        p=build_payload({'observation':obs,'goal':'executor validation','apps':apps})
        target=next(t for t in p['targets'] if t.get('editable'))
        obs=execute(['TYPE_TEXT',target['id'],'sample query'],obs)
        assert any(e['text']=='sample query' for e in obs['elements']), 'Text was not entered'
        obs=execute(['BACK'],obs);obs=execute(['HOME'],obs)
        obs=execute(['SWIPE',.5,.9,.5,.25],obs)
        report['drawer_package']=obs['package_name'];obs=execute(['HOME'],obs)
        report.update(status='passed',checks=['fresh emission + pixel bracket','preflight binding','open app','scroll down/up then correct menu','element click','slider value independently verified','replace text','back/home','free swipe'])
    except Exception as error:
        report.update(status='failed',error_type=type(error).__name__,error=str(error));raise
    finally:
        save(folder/'validation.json',report);env.close()

if __name__=='__main__':main()
