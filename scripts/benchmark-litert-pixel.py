#!/usr/bin/env python3
"""Compare actual Pixel inference variants without injecting any inputs."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse, importlib.util, json, pathlib, statistics
ROOT=pathlib.Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('pixel',ROOT/'scripts/flash-android16-gsi.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--install-apks',action='store_true');p.add_argument('--variants',nargs='+',choices=['baseline','compact','mtp','cpu','fast','fast_mtp','fast_cpu','fast_reverse','fast_think'],default=['baseline','compact','mtp','cpu','fast','fast_mtp','fast_cpu']);a=p.parse_args()
    out=ROOT/'artifacts/litert-optimization';out.mkdir(parents=True,exist_ok=True);h=m.USBHost()
    if h.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Reviewed Pixel required')
    if a.install_apks:
        for name in ('CausalityInference','CausalityAgent','CausalityAgentTests'):
            remote='/home/minjaekim/CausalityFlinger-device/'+name+'-litert.apk';h.upload(ROOT/'system_app/build/sdk'/f'{name}.apk',remote)
            output=h.adb('install','-r','-t',remote,timeout=120)[0];print(output,flush=True)
            if 'Success' not in output:raise RuntimeError('APK install failed')
    summary=json.loads((out/'benchmark-summary.json').read_text()) if (out/'benchmark-summary.json').exists() else {}
    for variant in a.variants:
        print('RUN '+variant,flush=True)
        text=h.adb('shell','am','instrument','-w','-e','variant',variant,'com.causalityflinger.agent.tests/com.causalityflinger.agent.LiteRtBenchmark',timeout=650)[0];(out/(variant+'-instrumentation.log')).write_text(text)
        raw=h.adb('shell','cat','/data/user/0/com.causalityflinger.agent/files/litert-optimization/'+variant+'.json')[0];(out/(variant+'.json')).write_text(raw);report=json.loads(raw)
        rows=report.get('cases',[])
        stats={'status':report['status'],'correct':report.get('correct',0),'total':report.get('total',0)}
        if rows:
            stats['median_wall_ms']=statistics.median(r['wall_ms'] for r in rows)
            stats['median_decode_tokens']=statistics.median(r['usage']['runtime']['decode_tokens'] for r in rows)
            stats['median_decode_tokens_per_second']=statistics.median(r['usage']['runtime']['decode_tokens_per_second'] for r in rows)
            stats['median_phases_ms']={key:statistics.median(r['usage']['runtime']['timing'][key] for r in rows) for key in rows[0]['usage']['runtime']['timing']}
        summary[variant]=stats;(out/'benchmark-summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(variant+': '+json.dumps(stats),flush=True)
        pid=h.adb('shell','pidof','com.causalityflinger.inference',check=False)[0].strip()
        if pid.isdecimal():
            logs=h.adb('logcat','-d','--pid='+pid,'-v','brief','-t','5000',timeout=30)[0]
            evidence='\n'.join(line for line in logs.splitlines() if any(k in line.lower() for k in ['opencl','drafter','speculat','mtp','causalitylitert']))
            (out/(variant+'-runtime.log')).write_text(evidence+'\n')
    print('Completed read-only benchmark. Quality failures remain failures; compare per-case outcomes and independent live validation before adopting a variant.',flush=True)
if __name__=='__main__':main()
