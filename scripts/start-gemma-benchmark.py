#!/usr/bin/env python3
"""Run the pinned NVIDIA inference server, exposing only physical GPU 6 or 7."""
try:
    from gpu_policy import apply_gpu_policy,docker_gpu_args
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy,docker_gpu_args
apply_gpu_policy()
import argparse,json,os,pathlib,socket,subprocess,sys

ROOT=pathlib.Path(__file__).resolve().parents[1]
NAME='causality-gemma-benchmark'

def run(*args,**kwargs):return subprocess.run(list(map(str,args)),check=True,cwd=ROOT,**kwargs)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--gpu',choices=['6','7'],default='7');parser.add_argument('--output',type=pathlib.Path,default=ROOT/'artifacts/gemma-baseline-20261130');args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    sock=ROOT/'benchmarks/runtime/gemma.sock'
    if sock.exists():
        with socket.socket(socket.AF_UNIX) as probe:
            try:probe.connect(str(sock))
            except ConnectionRefusedError:sock.unlink()
            else:raise RuntimeError('An inference server is already running; stop that server before rebuilding dependencies/compiler')
    uv=ROOT/'benchmarks/.tools/bin/uv';venv=ROOT/'benchmarks/.venv-litert';python=venv/'bin/python'
    if not python.exists():run(uv,'venv','--python',ROOT/'benchmarks/.python/cpython-3.11.14-linux-x86_64-gnu/bin/python3.11',venv)
    run(uv,'pip','sync','--python',python,'--native-tls',ROOT/'benchmarks/litert-requirements.lock')
    run(sys.executable,ROOT/'scripts/build-benchmark-prompt.py')
    config=json.loads((ROOT/'config/gui-benchmarks.json').read_text())
    inspected=subprocess.run(['docker','inspect',NAME],capture_output=True,text=True)
    if inspected.returncode:
        run('docker','run','-d','--name',NAME,'--label','causalityflinger.role=gemma-benchmark',*docker_gpu_args(args.gpu),
            '--memory=16g','--cpus=8','-v',f'{ROOT}:{ROOT}',
            '-v','/etc/vulkan/icd.d/nvidia_icd.json:/etc/vulkan/icd.d/nvidia_icd.json:ro',
            '-v','/usr/share/glvnd/egl_vendor.d/10_nvidia.json:/usr/share/glvnd/egl_vendor.d/10_nvidia.json:ro',
            '-w',ROOT,'--entrypoint','sleep',config['docker_image'],'infinity')
    else:
        info=json.loads(inspected.stdout)[0]
        if info['Config'].get('Labels',{}).get('causalityflinger.role')!='gemma-benchmark':raise RuntimeError('Unrelated inference container')
        requests=info['HostConfig'].get('DeviceRequests') or []
        ids=[i for request in requests for i in (request.get('DeviceIDs') or [])]
        if ids!=[args.gpu] or any(request.get('Count',0)!=0 for request in requests):raise RuntimeError('Existing inference container GPU exposure differs; stop/recreate only that dedicated container first')
        if not info['State']['Running']:run('docker','start',NAME)
        # Older local containers may predate the explicit Vulkan/EGL mounts.
        for host_path in ('/etc/vulkan/icd.d/nvidia_icd.json','/usr/share/glvnd/egl_vendor.d/10_nvidia.json'):
            exists=subprocess.run(['docker','exec',NAME,'test','-f',host_path])
            if exists.returncode:run('docker','cp',host_path,NAME+':'+host_path)
    run('docker','exec','--user',f'{os.getuid()}:{os.getgid()}',
        '-e',f'CAUSALITY_GPU_DEVICES={args.gpu}','-e','__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
        NAME,python,'-u','benchmarks/serve_gemma_nvidia.py','--output',args.output)

if __name__=='__main__':main()
