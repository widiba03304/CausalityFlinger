#!/usr/bin/env python3
"""Provision the pinned Gemma 4 E2B bundle and select LiteRT-LM on the reviewed Pixel."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib, importlib.util, json, pathlib, re, subprocess
ROOT=pathlib.Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('pixel',ROOT/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

def main():
    lock=json.loads((ROOT/'config/litert-lm.json').read_text())['model']
    model=ROOT/'downloads/models'/lock['file'];part=model.with_suffix(model.suffix+'.part')
    source=model if model.exists() else part
    digest=hashlib.sha256()
    with source.open('rb') as stream:
        while block:=stream.read(1024*1024):digest.update(block)
    if source.stat().st_size!=lock['bytes'] or digest.hexdigest()!=lock['sha256']:raise RuntimeError('Model hash mismatch')
    if source!=model:source.rename(model)
    host=m.USBHost()
    if host.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Reviewed Pixel 8 Pro required')
    remote='/home/minjaekim/CausalityFlinger-device/'
    for name in ('CausalityInference','CausalityAgent','CausalityAgentTests'):
        host.upload(ROOT/'system_app/build/sdk'/f'{name}.apk',remote+name+'-litert.apk')
        output=host.adb('install','-r','-t',remote+name+'-litert.apk',timeout=120)[0]
        if 'Success' not in output:raise RuntimeError('APK installation failed')
    host.upload(model,remote+model.name)
    host.adb('push',remote+model.name,'/data/local/tmp/causality-gemma4.litertlm',timeout=300)
    host.adb('root');host.adb('wait-for-device',timeout=30)
    output=host.adb('shell','pm','list','packages','-U','com.causalityflinger.agent')[0]
    uid=re.search(r'^package:com\.causalityflinger\.agent uid:(\d+)$',output,re.M).group(1)
    private='/data/user/0/com.causalityflinger.agent/cache/import-model.litertlm'
    try:
        host.adb('shell','cp','/data/local/tmp/causality-gemma4.litertlm',private,timeout=120)
        host.adb('shell','chown',uid+':'+uid,private);host.adb('shell','chmod','600',private);host.adb('shell','restorecon',private)
        output=host.adb('shell','am','instrument','-w','-e','mode','import','com.causalityflinger.agent.tests/com.causalityflinger.agent.LiteRtSmoke',timeout=180)[0]
        print(output,flush=True)
        if 'status=passed' not in output:raise RuntimeError('Gemma 4 import failed')
    finally:host.adb('shell','rm','-f',private,'/data/local/tmp/causality-gemma4.litertlm',check=False)
    print('Gemma 4 E2B IT imported with SHA-256 verification; LiteRT-LM selected.',flush=True)

if __name__=='__main__':main()
