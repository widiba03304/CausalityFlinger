#!/usr/bin/env python3
"""Control only the dedicated AndroidWorld container; never targets the physical phone."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,json,os,pathlib,subprocess,time
from world_instances import instance,inspect
ROOT=pathlib.Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'config/gui-benchmarks.json').read_text())
SLOT=instance();NAME=SLOT['container']

def docker(*args,check=True,**kwargs):return subprocess.run(['docker',*args],check=check,**kwargs)
def verify_container():
    return inspect(SLOT)
def run_inside(args,**kwargs):
    verify_container()
    env=['-e',f'PATH={ROOT}/benchmarks/.venv/bin:{ROOT}/benchmarks/.tools/bin:/opt/android-sdk/platform-tools:/opt/android-sdk/emulator:/opt/android-sdk/cmdline-tools/latest/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
         '-e',f'PYTHONPATH={ROOT}/benchmarks:{ROOT}/benchmarks/vendor/android_world',
         '-e',f'AVD_NAME={CONFIG["avd"]}',
         '-e',f'TMPDIR={SLOT["tmp"]}','-e',f'CAUSALITY_WORLD_SLOT={SLOT["id"]}','-e','TF_CPP_MIN_LOG_LEVEL=2',
         '-e','TF_NUM_INTEROP_THREADS=2','-e','TF_NUM_INTRAOP_THREADS=2']
    interactive=['-i'] if kwargs.get('stdin') is not None else []
    return docker('exec',*interactive,*env,'-w',str(ROOT),NAME,*args,**kwargs)
def start():
    info=verify_container()
    if not info['State']['Running']:docker('start',NAME)
    (ROOT/'benchmarks/runtime/tmp').mkdir(parents=True,exist_ok=True)
    state=run_inside(['adb','-s','emulator-5554','shell','getprop','sys.boot_completed'],check=False,capture_output=True,text=True)
    if state.returncode or state.stdout.strip()!='1':
        live=run_inside(['pgrep','-f','^/opt/android-sdk/emulator/qemu/.*-avd AndroidWorldAvd'],check=False,capture_output=True,text=True)
        if live.returncode:docker('exec','-d','-e',f'CAUSALITY_WORLD_SLOT={SLOT["id"]}',NAME,'bash',str(ROOT/'scripts/run-androidworld-instance.sh'))
    deadline=time.monotonic()+600
    while time.monotonic()<deadline:
        result=run_inside(['adb','-s','emulator-5554','shell','getprop','sys.boot_completed'],check=False,capture_output=True,text=True)
        if result.returncode==0 and result.stdout.strip()=='1':
            sdk=run_inside(['adb','-s','emulator-5554','shell','getprop','ro.build.version.sdk'],capture_output=True,text=True).stdout.strip()
            if sdk!='33':raise RuntimeError('Wrong API level; refusing to initialize benchmark')
            try:from benchmark_snapshots import restore_snapshots
            except ModuleNotFoundError:from scripts.benchmark_snapshots import restore_snapshots
            restore_snapshots(run_inside)
            print(f'AndroidWorldAvd ready: {NAME} / emulator-5554 / API 33 / slot {SLOT["id"]}');return
        time.sleep(2)
    raise RuntimeError('Emulator boot timeout; see artifacts/gui-benchmarks/emulator.log')
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['start','stop','status','exec']);parser.add_argument('args',nargs=argparse.REMAINDER);args=parser.parse_args()
    if args.command=='start':start()
    elif args.command=='stop':verify_container();docker('stop',NAME)
    elif args.command=='status':
        info=verify_container();data=pathlib.Path(CONFIG['dataset_cache'])
        shards=[p for p in data.glob('android_control-*') if p.is_file() and not p.name.endswith(('.json','.aria2'))]
        print(json.dumps({'container':NAME,'running':info['State']['Running'],'avd':CONFIG['avd'],'dataset_cache':str(data),
            'verified_androidcontrol_shards':len(list(data.glob('android_control-*.verified.json'))),
            'cached_shard_bytes_estimate':sum(min(p.stat().st_size,p.stat().st_blocks*512) for p in shards),
            'verified_shard_bytes':sum(p.stat().st_size for p in shards if pathlib.Path(str(p)+'.verified.json').exists())},indent=2))
        if info['State']['Running']:run_inside(['adb','devices','-l'])
    elif args.command=='exec':
        command=args.args[1:] if args.args[:1]==['--'] else args.args
        if not command:parser.error('exec requires a command')
        raise SystemExit(run_inside(command,check=False).returncode)
if __name__=='__main__':main()
