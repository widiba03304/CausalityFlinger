"""Check stable controls over a live camera preview, without any model decisions."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import pathlib

def main():
    from absl import flags
    from android_world.env import env_launcher
    from androidworld_runtime import FreshObserver,Executor,app_catalog
    from run_androidworld_v2 import persist_capture
    from run_gemma_benchmarks import save
    if not flags.FLAGS.is_parsed():flags.FLAGS(['dynamic_smoke'])
    folder=pathlib.Path('artifacts/gemma-world-v2-validation/dynamic');folder.mkdir(parents=True,exist_ok=True)
    env=env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb');observer=FreshObserver(env);executor=Executor(env,observer)
    report={'status':'running','kind':'model-free dynamic content validation','captures':[]}
    try:
        apps=app_catalog(env);app=next(a for a in apps if a['name']=='camera');obs=observer.fresh()[0]
        executor.execute({'action':'OPEN_APP','app':app},obs)
        for i in range(3):
            obs=persist_capture(folder,f'{i:03}',observer.fresh());save(folder/f'{i:03}.json',obs)
            report['captures'].append({'consistency':obs['consistency'],'capture':obs['capture']})
            assert obs['consistency']=='STABLE_BRACKETED',obs['consistency']
            assert obs['package_name']=='com.android.camera2',obs['package_name']
        executor.execute({'action':'HOME'},obs);report['status']='passed'
    except Exception as error:report.update(status='failed',error=str(error));raise
    finally:save(folder/'validation.json',report);env.close()

if __name__=='__main__':main()
