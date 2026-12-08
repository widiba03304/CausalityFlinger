#!/usr/bin/env python3
"""Reproduce pinned benchmark dependencies and an isolated API33 AndroidWorld environment."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,importlib.util,json,os,pathlib,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]

def run(*args,**kwargs):return subprocess.run(list(map(str,args)),check=True,cwd=ROOT,**kwargs)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reset-apps',action='store_true',help='Reinitialize apps only in the dedicated benchmark emulator')
    parser.add_argument('--download-shards',type=int,default=0,choices=range(21))
    args=parser.parse_args();config=json.loads((ROOT/'config/gui-benchmarks.json').read_text())
    bench=ROOT/'benchmarks';(bench/'runtime/tmp').mkdir(parents=True,exist_ok=True)
    tools=bench/'.tools';uv=tools/'bin/uv'
    if not uv.exists():
        run(sys.executable,'-m','venv',tools)
        run(tools/'bin/pip','install',f'uv=={config["uv"]}')
    python=bench/'.python'/f'cpython-{config["python"]}-linux-x86_64-gnu/bin/python3.11'
    if not python.exists():run(uv,'python','install',config['python'],'--install-dir',bench/'.python','--native-tls')
    upstream=bench/'vendor/android_world'
    if not (upstream/'.git').exists():
        run('git','clone','--filter=blob:none','--no-checkout','https://github.com/google-research/android_world.git',upstream)
        run('git','-C',upstream,'checkout','--detach',config['androidworld_commit'])
    head=subprocess.run(['git','-C',str(upstream),'rev-parse','HEAD'],capture_output=True,text=True)
    if head.returncode or head.stdout.strip()!=config['androidworld_commit']:
        if subprocess.check_output(['git','-C',str(upstream),'status','--porcelain'],text=True).strip():raise RuntimeError('Upstream checkout has local changes; refusing to overwrite')
        run('git','-C',upstream,'checkout','--detach',config['androidworld_commit'])
    venv=bench/'.venv';venv_python=venv/'bin/python'
    if not venv_python.exists():run(uv,'venv','--python',python,venv)
    lock=bench/'requirements.lock'
    if lock.exists():
        run(uv,'pip','sync','--python',venv_python,'--native-tls',lock)
        run(uv,'pip','install','--python',venv_python,'--native-tls','--no-deps','-e',upstream)
    else:run(uv,'pip','install','--python',venv_python,'--native-tls','-e',upstream,'tensorflow-cpu==2.19.1','imageio-ffmpeg==0.6.0','openai','pillow','matplotlib==3.10.7')
    ffmpeg=subprocess.check_output([str(venv_python),'-c','import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())'],text=True).strip()
    link=tools/'bin/ffmpeg'
    if not link.exists():link.symlink_to(ffmpeg)
    cache=pathlib.Path(config['dataset_cache']);cache.mkdir(parents=True,exist_ok=True)
    (bench/'data').mkdir(exist_ok=True)
    data_link=bench/'data/androidcontrol'
    if not data_link.exists():data_link.symlink_to(cache,target_is_directory=True)
    image_dir=bench/'runtime/sdk-api33';image_dir.mkdir(parents=True,exist_ok=True)
    existing=subprocess.run(['docker','inspect',config['container']],capture_output=True,text=True)
    if existing.returncode:
        run('docker','run','-d','--name',config['container'],'--label','causalityflinger.role=gui-benchmarks','--user','0:0','--device=/dev/kvm','--shm-size=2g','--cpus=8','--memory=12g',
            '-v',f'{ROOT}:{ROOT}','-v',f'{cache.parent}:{cache.parent}','-v',f'{image_dir}:/opt/android-sdk/system-images/android-33',
            '-e',f'ANDROID_AVD_HOME={bench}/runtime/avd','-e',f'ANDROID_USER_HOME={bench}/runtime/android-user','-e',f'AVD_NAME={config["avd"]}',
            '-w',ROOT,'--entrypoint','sleep',config['docker_image'],'infinity')
    else:
        info=json.loads(existing.stdout)[0]
        if info['Config'].get('Labels',{}).get('causalityflinger.role')!='gui-benchmarks':raise RuntimeError('Unrelated container name in use')
        if not info['State']['Running']:run('docker','start',config['container'])
    native_check=subprocess.run(['docker','exec',config['container'],'bash','-c','ldconfig -p | grep -q libgthread-2.0 && command -v ffprobe >/dev/null && command -v aria2c >/dev/null'])
    if native_check.returncode:
        run('docker','exec',config['container'],'bash','-c','apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 libsm6 libxext6 libxrender1 ffmpeg aria2')
    if not (image_dir/'google_apis/x86_64/package.xml').exists():run('docker','exec',config['container'],'sdkmanager','--install',config['system_image'])
    run('docker','exec',config['container'],'python3','-c',
        'from pathlib import Path;p=Path.home()/"Android/Sdk";p.parent.mkdir(parents=True,exist_ok=True);p.exists() or p.symlink_to("/opt/android-sdk",target_is_directory=True)')
    from xml.etree import ElementTree
    package=ElementTree.parse(image_dir/'google_apis/x86_64/package.xml').getroot()
    revision=package.find('.//revision/major')
    if revision is None or int(revision.text)!=config['system_image_revision']:raise RuntimeError('System image revision changed; update the benchmark lock explicitly')
    run(sys.executable,ROOT/'scripts/gui-benchmarks.py','start')
    marker=ROOT/'artifacts/gui-benchmarks/androidworld/validation.json'
    command=['python',str(bench/'androidworld_smoke.py'),'--check-bootstrap']
    if args.reset_apps or not marker.exists() or json.loads(marker.read_text()).get('status')!='passed':command.append('--setup-apps')
    run(sys.executable,ROOT/'scripts/gui-benchmarks.py','exec','--',*command)
    import importlib.util
    spec=importlib.util.spec_from_file_location('gui_benchmarks',ROOT/'scripts/gui-benchmarks.py');controller=importlib.util.module_from_spec(spec);spec.loader.exec_module(controller)
    try:from benchmark_snapshots import save_snapshots
    except ModuleNotFoundError:from scripts.benchmark_snapshots import save_snapshots
    save_snapshots(controller.run_inside)
    if args.download_shards:run(sys.executable,ROOT/'scripts/gui-benchmarks.py','exec','--','python',ROOT/'scripts/download-androidcontrol.py','--shards',args.download_shards,'--workers','8','--engine','aria2')
    run('docker','exec',config['container'],'chown','-R',f'{os.getuid()}:{os.getgid()}',bench/'runtime',cache,ROOT/'artifacts/gui-benchmarks')

if __name__=='__main__':main()
