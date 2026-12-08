#!/usr/bin/env python3
"""Validate OpenCL math, actual GPU model dispatch, isolation, cancellation and prompt actions."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,importlib.util,json,pathlib,re,subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('pixel',ROOT/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--install-apks',action='store_true');parser.add_argument('--mode',choices=['opencl','probe','cancel','unit','all'],default='all');parser.add_argument('--prompt',action='store_true');args=parser.parse_args()
    out=ROOT/'artifacts/opencl-llama';out.mkdir(parents=True,exist_ok=True);host=m.USBHost()
    if host.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Reviewed physical Pixel required')
    if args.install_apks:
        for name in ('CausalityAgent','CausalityAgentTests'):
            remote='/home/minjaekim/CausalityFlinger-device/'+name+'-opencl.apk';host.upload(ROOT/'system_app/build/sdk'/f'{name}.apk',remote)
            result=host.adb('install','-r','-t',remote,timeout=120)[0];print(result,flush=True)
            if 'Success' not in result:raise RuntimeError('APK install failed')
    modes=['opencl','probe','cancel'] if args.mode=='all' else [] if args.mode=='unit' else [args.mode]
    for mode in modes:
        print('RUN '+mode,flush=True)
        result=host.adb('shell','am','instrument','-w','-e','mode',mode,'com.causalityflinger.agent.tests/com.causalityflinger.agent.LocalLlamaSmoke',timeout=500)[0]
        print(result,flush=True)
        report=host.adb('shell','cat','/data/user/0/com.causalityflinger.agent/files/local-llama/'+mode+'.json')[0];(out/f'{mode}.json').write_text(report)
        if 'status=passed' not in result:raise RuntimeError(mode+' failed: '+report)
        parsed=json.loads(report)
        if mode=='probe':
            for decision in ('click','done'):
                runtime=parsed[decision]['usage']['runtime'];compute=runtime['compute']
                if runtime['gpu_matmul_calls_this_inference']<=0 or compute['engine']!='OpenCL' or compute['gpu_kernel_time_ns']<=0 or compute['gpu_q8_matmul_calls']<=0:raise RuntimeError('GPU dispatch evidence missing')
    if args.mode in ('all','unit'):
        result=host.adb('shell','am','instrument','-w','com.causalityflinger.agent.tests/android.test.InstrumentationTestRunner',timeout=150)[0];(out/'device-tests.log').write_text(result);print(result,flush=True)
        if not re.search(r'OK \(\d+ tests\)',result):raise RuntimeError('Device suite failed')
    if args.prompt:subprocess.run(['python3',str(ROOT/'scripts/pixel-prompt-demo.py'),'--on-device','--opencl'],check=True)
    print('PASS: '+args.mode,flush=True)
if __name__=='__main__':main()
