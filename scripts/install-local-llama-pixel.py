#!/usr/bin/env python3
"""Install the ARM64 backend and pinned official GGUF on the reviewed Pixel via its USB SSH host."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,hashlib,importlib.util,json,pathlib,re,subprocess,urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('pixel',ROOT/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--skip-build',action='store_true');args=parser.parse_args()
    lock=json.loads((ROOT/'config/llama-cpp.json').read_text());model=ROOT/'downloads/models'/lock['model_filename'];model.parent.mkdir(parents=True,exist_ok=True)
    if not model.exists():
        url='https://huggingface.co/'+lock['model_repository']+'/resolve/'+lock['model_revision']+'/'+lock['model_filename']
        temporary=model.with_suffix('.gguf.part')
        with urllib.request.urlopen(url,timeout=60) as source,temporary.open('wb') as output:
            import shutil;shutil.copyfileobj(source,output,1024*1024)
        temporary.rename(model)
    digest=hashlib.sha256()
    with model.open('rb') as stream:
        while block:=stream.read(1024*1024):digest.update(block)
    if model.stat().st_size!=lock['model_bytes'] or digest.hexdigest()!=lock['model_sha256']:raise RuntimeError('GGUF hash does not match lock file')
    if not args.skip_build:subprocess.run(['bash',str(ROOT/'scripts/build-agent-sdk.sh')],check=True)
    host=m.USBHost()
    if host.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Expected reviewed physical Pixel 8 Pro')
    remote='/home/minjaekim/CausalityFlinger-device/'
    for name in ('CausalityAgent','CausalityAgentTests'):
        host.upload(ROOT/'system_app/build/sdk'/f'{name}.apk',remote+name+'-local.apk');output=host.adb('install','-r','-t',remote+name+'-local.apk',timeout=120)[0]
        if 'Success' not in output:raise RuntimeError('APK installation failed')
    host.upload(model,remote+model.name)
    host.adb('push',remote+model.name,'/data/local/tmp/causality-qwen.gguf',timeout=180)
    host.adb('root');host.adb('wait-for-device',timeout=30)
    output=host.adb('shell','pm','list','packages','-U','com.causalityflinger.agent')[0]
    uid=re.search(r'^package:com\.causalityflinger\.agent uid:(\d+)$',output,re.M).group(1)
    private='/data/user/0/com.causalityflinger.agent/cache/import-model.gguf'
    try:
        host.adb('shell','cp','/data/local/tmp/causality-qwen.gguf',private,timeout=90)
        host.adb('shell','chown',uid+':'+uid,private);host.adb('shell','chmod','600',private);host.adb('shell','restorecon',private)
        result=host.adb('shell','am','instrument','-w','-e','mode','import','com.causalityflinger.agent.tests/com.causalityflinger.agent.LocalLlamaSmoke',timeout=120)[0]
        if 'status=passed' not in result:raise RuntimeError('Model import did not pass: '+result)
    finally:host.adb('shell','rm','-f',private,'/data/local/tmp/causality-qwen.gguf',check=False)
    print('Installed llama.cpp and verified GGUF; selected on-device backend. Open Agent Settings to switch backends.')
if __name__=='__main__':main()
