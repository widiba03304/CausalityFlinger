#!/usr/bin/env python3
"""Read-only synthetic navigation comparisons using the installed Pixel Gemma backend."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse
import importlib.util
import json
import pathlib
import statistics

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pixel',ROOT/'scripts/flash-android16-gsi.py')
pixel=importlib.util.module_from_spec(spec);spec.loader.exec_module(pixel)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install-tests',action='store_true')
    args=parser.parse_args()
    out=ROOT/'artifacts/navigation-diagnosis';out.mkdir(exist_ok=True)
    host=pixel.USBHost()
    if host.prop('ro.product.vendor.device')!='husky':raise RuntimeError('Reviewed Pixel required')
    if args.install_tests:
        remote='/home/minjaekim/CausalityFlinger-device/CausalityAgentTests-diagnosis.apk'
        host.upload(ROOT/'system_app/build/sdk/CausalityAgentTests.apk',remote)
        result=host.adb('install','-r','-t',remote,timeout=120)[0]
        print(result,flush=True)
        if 'Success' not in result:raise RuntimeError('Test APK installation failed')
    result=host.adb('shell','am','instrument','-w','com.causalityflinger.agent.tests/com.causalityflinger.agent.NavigationDiagnosis',timeout=1000)[0]
    (out/'instrumentation.log').write_text(result);print(result,flush=True)
    raw=host.adb('shell','cat','/data/user/0/com.causalityflinger.agent/files/navigation-diagnosis/report.json')[0]
    (out/'report.json').write_text(raw);report=json.loads(raw)
    summary={}
    for row in report.get('cases',[]):
        group=summary.setdefault(row['variant'],{'correct':0,'total':0,'rows':[]})
        group['correct']+=int(row['correct']);group['total']+=1
        group['rows'].append({k:row.get(k) for k in ('case','correct','action','element_id','wall_ms','error_code','raw_responses')})
    for group in summary.values():group['median_wall_ms']=statistics.median(row['wall_ms'] for row in group['rows'])
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({name:{k:v for k,v in group.items() if k!='rows'} for name,group in summary.items()},ensure_ascii=False),flush=True)
    if report.get('total')!=24 or report.get('input_events')!=0:raise RuntimeError('Diagnostic run incomplete')
    print('Read-only diagnosis finished. Quality failures remain recorded as failures.',flush=True)

if __name__=='__main__':main()
