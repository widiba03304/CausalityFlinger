#!/usr/bin/env python3
"""Check real Gemma 4 GPU decisions, model reuse, permission separation and cancellation."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse, importlib.util, json, pathlib, re, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('pixel',ROOT/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--install-apks',action='store_true');p.add_argument('--mode',choices=['startup','probe','scroll','resident','cancel','recovery','unit','all'],default='all');p.add_argument('--output-dir',type=pathlib.Path,default=ROOT/'artifacts/litert-gemma4');a=p.parse_args()
    out=a.output_dir;out.mkdir(parents=True,exist_ok=True);host=m.USBHost()
    if host.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Reviewed Pixel required')
    if a.install_apks:
        for name in ('CausalityInference','CausalityAgent','CausalityAgentTests'):
            remote='/home/minjaekim/CausalityFlinger-device/'+name+'-litert.apk';host.upload(ROOT/'system_app/build/sdk'/f'{name}.apk',remote)
            result=host.adb('install','-r','-t',remote,timeout=120)[0];print(result,flush=True)
            if 'Success' not in result:raise RuntimeError('APK installation failed')
    inference_pid=None
    startup=None
    if a.mode in ('all','startup'):host.adb('shell','am','force-stop','com.causalityflinger.inference')
    for mode in (['startup','probe','scroll','resident','cancel','recovery'] if a.mode=='all' else [] if a.mode=='unit' else [a.mode]):
        print('RUN '+mode,flush=True)
        result=host.adb('shell','am','instrument','-w','-e','mode',mode,'com.causalityflinger.agent.tests/com.causalityflinger.agent.LiteRtSmoke',timeout=400)[0];print(result,flush=True)
        raw=host.adb('shell','cat','/data/user/0/com.causalityflinger.agent/files/litert-gemma4/'+mode+'.json')[0];(out/(mode+'.json')).write_text(raw)
        if 'status=passed' not in result:raise RuntimeError(mode+' failed: '+raw)
        if mode=='startup':
            startup=json.loads(raw)['before_any_inference'];inference_pid=str(startup['pid'])
            host.adb('shell','am','force-stop','com.causalityflinger.agent');time.sleep(2)
            pid=host.adb('shell','pidof','com.causalityflinger.inference',check=False)[0].strip()
            lifetime={'startup_pid':inference_pid,'pid_after_agent_force_stop':pid,'survived_agent_force_stop':pid==inference_pid}
            (out/'lifetime.json').write_text(json.dumps(lifetime,indent=2)+'\n')
            if pid!=inference_pid:raise RuntimeError('Resident model died when the Agent task/process ended')
        if mode=='probe':
            inference_pid=host.adb('shell','pidof','com.causalityflinger.inference')[0].strip()
            if startup:
                first=json.loads(raw)['click']['usage']
                if first['service_instance_id']!=startup['service_instance_id'] or not first['runtime']['model_cache_hit']:raise RuntimeError('First prompt did not reuse the startup-preloaded model')
        if mode=='cancel':time.sleep(2)
    pid=inference_pid or host.adb('shell','pidof','com.causalityflinger.inference')[0].strip()
    log_args=['logcat','-d','-v','brief','-t','12000']
    if pid.isdecimal():log_args.append('--pid='+pid)
    logs=host.adb(*log_args,timeout=30)[0]
    evidence='\n'.join(line for line in logs.splitlines() if any(key in line for key in ['Created default OpenCL','Loaded OpenCL library','OpenCL device','OpenCL context','OpenCL command','LlmOpenCl','gpu_backend_opencl','CausalityLiteRT']))
    (out/'opencl-runtime.log').write_text(evidence+'\n')
    if a.mode in ('all','probe') and 'OpenCL device' not in evidence:raise RuntimeError('Actual OpenCL runtime evidence missing')
    if a.mode in ('all','unit'):
        result=host.adb('shell','am','instrument','-w','com.causalityflinger.agent.tests/android.test.InstrumentationTestRunner',timeout=150)[0]
        (out/'device-tests.log').write_text(result);print(result,flush=True)
        if not re.search(r'OK \(\d+ tests\)',result):raise RuntimeError('Device unit suite failed')
    print('PASS: '+a.mode,flush=True)
if __name__=='__main__':main()
