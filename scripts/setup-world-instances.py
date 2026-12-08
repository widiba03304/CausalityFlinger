#!/usr/bin/env python3
"""Cold-clone the stopped reference AVD, then boot isolated, GPU-free instances."""
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import json,pathlib,subprocess,time
from world_instances import ROOT,slots,inspect
def run(*args,**kwargs):return subprocess.run(list(map(str,args)),check=True,**kwargs)
def main():
    base=slots()[0];image='causality-androidworld-parallel:20261203';out=ROOT/'artifacts/vision-matrix-v2-20261203/parallel-migration'
    # Caller checkpoints workers and stops the base emulator before this snapshot.
    live=subprocess.run(['docker','exec',base['container'],'pgrep','-f','^/opt/android-sdk/emulator/qemu/'],capture_output=True)
    if live.returncode==0:raise RuntimeError('Stop reference emulator before cold cloning')
    run('docker','commit','--pause=true',base['container'],image,stdout=subprocess.DEVNULL)
    parent=pathlib.Path('/var/tmp/causalityflinger-benchmarks-1024');sdk=ROOT/'benchmarks/runtime/sdk-api33'
    for slot in slots()[1:]:
        home=pathlib.Path(slot['avd_home']);home.mkdir(parents=True,exist_ok=True)
        exists=subprocess.run(['docker','inspect',slot['container']],capture_output=True).returncode==0
        if not exists:
            target=home/'AndroidWorldAvd.avd'
            if target.exists():raise RuntimeError('Refusing to overwrite existing cloned userdata')
            run('docker','exec',base['container'],'cp','-a','--reflink=auto','--sparse=always',pathlib.Path(base['avd_home'])/'AndroidWorldAvd.avd',target)
            run('docker','exec',base['container'],'chown','-R','1024:1025',home)
            for name in ('hardware-qemu.ini.lock','multiinstance.lock'): (target/name).unlink(missing_ok=True)
            (home/'AndroidWorldAvd.ini').write_text(f'avd.ini.encoding=UTF-8\npath={target}\ntarget=android-33\n')
            run('docker','run','-d','--name',slot['container'],'--label','causalityflinger.role=gui-benchmarks','--label',f'causalityflinger.world_slot={slot["id"]}',
                '--user','0:0','--device=/dev/kvm','--shm-size=2g','--cpus=8','--memory=12g','-v',f'{ROOT}:{ROOT}','-v',f'{parent}:{parent}',
                '-v',f'{sdk}:/opt/android-sdk/system-images/android-33:ro','-e',f'ANDROID_AVD_HOME={home}','-e',f'ANDROID_USER_HOME={slot["android_user_home"]}',
                '-e',f'TMPDIR={slot["tmp"]}','-e',f'CAUSALITY_WORLD_SLOT={slot["id"]}','-e','AVD_NAME=AndroidWorldAvd','-w',ROOT,'--entrypoint','sleep',image,'infinity',stdout=subprocess.DEVNULL)
        inspect(slot)
    for slot in slots():
        inspect(slot)
        if subprocess.run(['docker','exec',slot['container'],'pgrep','-f','^/opt/android-sdk/emulator/qemu/'],capture_output=True).returncode: 
            log=(out/f'emulator-{slot["id"]}.log').open('a')
            run('docker','exec','-d','-e',f'CAUSALITY_WORLD_SLOT={slot["id"]}',slot['container'],'bash',ROOT/'scripts/run-androidworld-instance.sh',stdout=log,stderr=subprocess.STDOUT);log.close()
    deadline=time.monotonic()+600
    for slot in slots():
        adb=['docker','exec',slot['container'],'/opt/android-sdk/platform-tools/adb','-s','emulator-5554']
        while time.monotonic()<deadline:
            result=subprocess.run(adb+['shell','getprop','sys.boot_completed'],capture_output=True,text=True)
            if result.returncode==0 and result.stdout.strip()=='1':break
            time.sleep(2)
        else:raise RuntimeError('Instance boot timeout '+str(slot['id']))
        run(*adb,'root',stdout=subprocess.DEVNULL);run(*adb,'wait-for-device')
        run(*adb,'shell','cmd','wifi','connect-network','AndroidWifi','open',stdout=subprocess.DEVNULL)
        print('INSTANCE_BOOTED',slot['id'],slot['container'],flush=True)
    (out/'instances.json').write_text(json.dumps(slots(),indent=2)+'\n')
if __name__=='__main__':main()
