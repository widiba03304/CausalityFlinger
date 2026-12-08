"""Infrastructure test using official AndroidWorld evaluators, not an LLM score."""

import sys as _gpu_sys, pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/"scripts"))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,json,os,pathlib,subprocess,time
from absl import flags
from absl import logging
from android_world.env import adb_utils,env_launcher,json_action
from android_world.env.setup_device import setup
from android_world.task_evals.single import clock

ROOT=pathlib.Path(__file__).resolve().parents[1]
ADB='/opt/android-sdk/platform-tools/adb'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--setup-apps',action='store_true');parser.add_argument('--check-bootstrap',action='store_true');parser.add_argument('--output',type=pathlib.Path);args=parser.parse_args()
    if not flags.FLAGS.is_parsed():flags.FLAGS(['androidworld_smoke'])
    logging.set_verbosity(logging.INFO)
    serials=subprocess.check_output([ADB,'devices'],text=True)
    if 'emulator-5554\tdevice' not in serials:raise RuntimeError('Dedicated emulator is not available')
    if subprocess.check_output([ADB,'-s','emulator-5554','shell','getprop','ro.build.version.sdk'],text=True).strip()!='33':raise RuntimeError('Refusing a non-reference device')
    out=args.output or ROOT/'artifacts/gui-benchmarks/androidworld';out.mkdir(parents=True,exist_ok=True)
    report={'status':'running','test_kind':'deterministic infrastructure smoke, not agent accuracy','cloud_model_used':False}
    env=None;task=None
    try:
        env=env_launcher.load_and_setup_env(console_port=5554,grpc_port=8554,adb_path=ADB,emulator_setup=args.setup_apps)
        packages=setup.get_installed_packages(env)
        app_status={app.app_name:app.package_name() in packages for app in setup._APPS}
        report['installed_apps']=app_status
        if not all(app_status.values()):raise RuntimeError('Official benchmark apps missing: '+str([name for name,present in app_status.items() if not present]))
        if args.setup_apps or args.check_bootstrap:
            from androidworld_app_checks import check_bootstrap_apps
            report['bootstrap_checks']=check_bootstrap_apps(env)
            # UIAutomator temporarily owns Android's automation connection.
            # Reconnect the official forwarder before testing agent I/O.
            env.close()
            env=env_launcher.load_and_setup_env(console_port=5554,grpc_port=8554,adb_path=ADB)
        state=env.get_state(wait_to_stabilize=True)
        report['initial_pixels_shape']=list(state.pixels.shape);report['initial_ui_elements']=len(state.ui_elements)
        if not state.ui_elements:raise RuntimeError('Accessibility forwarding returned no UI elements')
        task=clock.ClockStopWatchRunning({});task.initialize_task(env)
        report['task']=task.name;report['initial_success']=task.is_successful(env)
        if report['initial_success']!=0:raise RuntimeError('Task was already satisfied after initialization')
        adb_utils.launch_app('clock',env.controller)
        steps=[]
        def click_label(label):
            for attempt in range(8):
                state=env.get_state(wait_to_stabilize=True)
                candidates=[i for i,e in enumerate(state.ui_elements) if (e.text==label or e.content_description==label) and e.is_visible is not False]
                if candidates:
                    index=next((i for i in candidates if state.ui_elements[i].is_clickable),candidates[0])
                    env.execute_action(json_action.JSONAction(action_type='click',index=index));steps.append({'click':label,'index':index});time.sleep(.7);return
                time.sleep(.5)
            raise RuntimeError('Expected Clock control not found: '+label)
        click_label('Stopwatch');click_label('Start')
        report['actions']=steps
        deadline=time.monotonic()+12
        report['evaluator_observations']=[]
        while True:
            report['final_success']=task.is_successful(env)
            report['evaluator_observations'].append(report['final_success'])
            if report['final_success']==1 or time.monotonic()>=deadline:break
            time.sleep(.5)
        if report['final_success']!=1:raise RuntimeError('Official Clock evaluator did not confirm the action effect')
        state=env.get_state(wait_to_stabilize=True)
        from PIL import Image
        Image.fromarray(state.pixels).save(out/'stopwatch.png')
        report['status']='passed'
    except Exception as error:
        report['status']='failed';report['error_type']=type(error).__name__;report['error']=str(error)
        raise
    finally:
        if task is not None and task.initialized and env is not None:
            try:task.tear_down(env)
            except Exception as error:report['cleanup_error']=type(error).__name__
        if env is not None:env.close()
        (out/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
