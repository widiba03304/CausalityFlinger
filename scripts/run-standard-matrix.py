#!/usr/bin/env python3
"""Run every model on both complete benchmarks; GPU 6 CUDA and GPU 7 LiteRT lanes."""
try:
    from gpu_policy import apply_gpu_policy,docker_gpu_args
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy,docker_gpu_args
apply_gpu_policy()
import argparse,concurrent.futures,contextlib,fcntl,hashlib,json,os,pathlib,re,shutil,signal,socket,subprocess,sys,time,threading
ROOT=pathlib.Path(__file__).resolve().parents[1];CONFIG=json.loads((ROOT/'config/gui-benchmark-standard.json').read_text());OUT=pathlib.Path(CONFIG['storage'])
ABORT=threading.Event()
sys.path.insert(0,str(ROOT/'benchmarks'))
from matrix_client import socket_path,infer
from world_instances import slots as world_slots,inspect as inspect_world
PARALLEL=json.loads((ROOT/'config/androidworld-parallel.json').read_text())

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.part');tmp.write_text(json.dumps(value,indent=2)+'\n');tmp.replace(path)
def read(path):return json.loads(path.read_text())
def run(*args,**kw):return subprocess.run(list(map(str,args)),check=True,cwd=ROOT,**kw)
def spawn(command,log,env=None):
    stream=log.open('a');p=subprocess.Popen(list(map(str,command)),cwd=ROOT,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,env=env);stream.close();return p
def weight(model):return pathlib.Path(model.get('existing_path',str(OUT.parent/'model-cache'/model.get('cache_filename',model['filename']))))
def receipt(model):return OUT.parent/'model-cache'/(model['id']+'.verified.json')

def ensure_litert_container():
    name='causality-matrix-litert-7';result=subprocess.run(['docker','inspect',name],capture_output=True,text=True)
    if result.returncode:
        image=read(ROOT/'config/gui-benchmarks.json')['docker_image']
        run('docker','run','-d','--name',name,'--label','causalityflinger.role=matrix-litert',*docker_gpu_args('7'),
            '--memory=16g','--cpus=8','-v',f'{ROOT}:{ROOT}','-v',f'{OUT.parent}:{OUT.parent}',
            '-v','/etc/vulkan/icd.d/nvidia_icd.json:/etc/vulkan/icd.d/nvidia_icd.json:ro',
            '-v','/usr/share/glvnd/egl_vendor.d/10_nvidia.json:/usr/share/glvnd/egl_vendor.d/10_nvidia.json:ro',
            '-w',ROOT,'--entrypoint','sleep',image,'infinity')
    else:
        info=json.loads(result.stdout)[0];requests=info['HostConfig'].get('DeviceRequests') or []
        if info['Config'].get('Labels',{}).get('causalityflinger.role')!='matrix-litert' or [d for r in requests for d in r.get('DeviceIDs',[])]!=['7'] or any(r.get('Count',0)!=0 for r in requests):raise RuntimeError('Unrelated or incorrectly restricted LiteRT container')
        if not info['State']['Running']:run('docker','start',name)
    return name

@contextlib.contextmanager
def backend(model):
    folder=OUT/model['id'];folder.mkdir(exist_ok=True);sock=socket_path(model['id']);processes=[];gemma=model['backend']=='litert-vulkan'
    if sock.exists():
        with socket.socket(socket.AF_UNIX) as probe:
            try:probe.connect(str(sock))
            except ConnectionRefusedError:sock.unlink()
            else:raise RuntimeError('Another live backend owns '+str(sock))
    env={**os.environ,'CAUSALITY_GPU_DEVICES':'6','CAUSALITY_PHYSICAL_GPU_DEVICES':'6','CUDA_VISIBLE_DEVICES':'6','NVIDIA_VISIBLE_DEVICES':'6','CUDA_DEVICE_ORDER':'PCI_BUS_ID'}
    try:
        if gemma:
            container=ensure_litert_container();command=['docker','exec','--user',f'{os.getuid()}:{os.getgid()}','-e','CAUSALITY_GPU_DEVICES=7','-e','__EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/10_nvidia.json',container,ROOT/'benchmarks/.venv-litert/bin/python','-u','benchmarks/serve_matrix.py','--model-id',model['id']]
        else:
            binary=OUT.parent/'llama-cuda/bin/llama-server'
            if not binary.exists():raise RuntimeError('Build scripts/build-benchmark-cuda.sh first')
            command=[binary,'--model',weight(model),'--alias',model['id'],'--host','127.0.0.1','--port','18606','--ctx-size',str(CONFIG['generation']['context_tokens']*8),'--parallel','8','--n-gpu-layers','99','--threads','8','--threads-batch','8','--batch-size','2048','--ubatch-size','512','--flash-attn','on','--cache-type-k','f16','--cache-type-v','f16','--fit','off','--jinja','--no-webui']
            if model.get('vision'):
                projector=next(x for x in model.get('auxiliary_files',[]) if 'mmproj' in x['id'])
                if not receipt(projector).exists():raise RuntimeError('Vision projector is not verified')
                command+=['--mmproj',weight(projector),'--image-min-tokens',str(CONFIG['vision']['qwen_min_image_tokens']),'--image-max-tokens',str(CONFIG['vision']['qwen_max_image_tokens'])]
            p=spawn(command,folder/'cuda-server.log',env);processes.append(p)
            save(folder/'cuda-launch.json',{'pid':p.pid,'command':list(map(str,command)),'physical_gpu':6,'cuda_runtime_ordinal':0,'environment':{k:env[k] for k in ('CAUSALITY_GPU_DEVICES','CUDA_VISIBLE_DEVICES','CUDA_DEVICE_ORDER')},'llama_cpp_revision':subprocess.check_output(['git','-C',str(ROOT/'third_party/llama.cpp'),'rev-parse','HEAD'],text=True).strip(),'physical_gpu_identity':subprocess.check_output(['nvidia-smi','-i','6','--query-gpu=index,uuid,name','--format=csv,noheader'],text=True).strip()})
            from serve_matrix import http
            for _ in range(300):
                if p.poll() is not None:raise RuntimeError('CUDA server exited; inspect cuda-server.log')
                try:
                    if http('http://127.0.0.1:18606/health').get('status')=='ok':break
                except Exception:pass
                time.sleep(1)
            else:raise RuntimeError('CUDA server startup timeout')
            command=[sys.executable,'-u','benchmarks/serve_matrix.py','--model-id',model['id']]
        p=spawn(command,folder/'adapter.log',None if gemma else env);processes.append(p)
        for _ in range(300):
            if p.poll() is not None:raise RuntimeError('Inference adapter exited; inspect adapter.log')
            if sock.exists() and (folder/'inference-server.json').exists():break
            time.sleep(1)
        else:raise RuntimeError('Adapter readiness timeout')
        yield processes
    finally:
        if gemma:
            subprocess.run(['docker','exec','causality-matrix-litert-7','pkill','-TERM','-f','benchmarks/serve_matrix.py --model-id '+re.escape(model['id'])+'($| )'],capture_output=True)
        for p in reversed(processes):
            if p.poll() is None:
                p.terminate()
                try:p.wait(timeout=30)
                except subprocess.TimeoutExpired:p.kill();p.wait()
        if sock.exists():sock.unlink()

def warmup(model):
    if CONFIG.get('vision',{}).get('required'):
        run(sys.executable,'scripts/gui-benchmarks.py','exec','--','python','-u','benchmarks/validate_matrix_vision.py','--model-id',model['id'])
        run(sys.executable,'scripts/gui-benchmarks.py','exec','--','python','-u','benchmarks/validate_reference_protocol.py','--model-id',model['id'])
        return
    # Synthetic, not a benchmark subset or a source of reported accuracy.
    from androidworld_policy import observe
    from androidworld_policy_v3 import decorate
    node={'unique_id':1,'text':'Confirm','class_name':'android.widget.Button','package_name':'fixture.test','is_visible_to_user':True,'is_enabled':True,'is_clickable':True,'bounds_in_screen':{'left':10,'top':300,'right':300,'bottom':450}}
    forest={'windows':[{'is_active':True,'window_type':'TYPE_APPLICATION','tree':{'nodes':[node]}}]};obs=decorate(observe(forest,1080,2400,'synthetic-warmup'),forest)
    replies=[infer(model['id'],obs,goal) for goal in ('Tap Confirm.','The requested task is already complete. Finish now.')]
    save(OUT/model['id']/'synthetic-validation.json',{'kind':'synthetic format/transport smoke only; excluded from benchmark score','replies':replies})
    if any(r['status']!='ok' for r in replies):raise RuntimeError('Native schema/transport smoke failed; no benchmark launched')

def stop_worker(model,kind,p):
    if p.poll() is not None:return
    world=kind.startswith('androidworld-slot-');script='run_world_reference.py' if world else 'run_control_reference.py'
    container=next(s['container'] for s in world_slots() if s['id']==int(kind.rsplit('-',1)[1])) if world else 'causality-androidworld'
    subprocess.run(['docker','exec',container,'pkill','-TERM','-f','benchmarks/'+script+' --model-id '+re.escape(model['id'])+'($| )'],capture_output=True)
    try:p.wait(timeout=30)
    except subprocess.TimeoutExpired:p.terminate()

def benchmark_worker(model,kind,script,slot):
    inspect_world(next(s for s in world_slots() if s['id']==slot))
    command=[sys.executable,'scripts/gui-benchmarks.py','exec','--','python','-u','benchmarks/'+script,'--model-id',model['id']]
    if kind=='androidcontrol':
        command+=['--workers','1' if model['backend']=='litert-vulkan' else '4']
    elif script=='run_world_reference.py':
        command+=['--legacy-policy']
    return spawn(command,OUT/model['id']/(kind+'-run.log'),{**os.environ,'CAUSALITY_WORLD_SLOT':str(slot)})

def world_ready(slot):
    try:
        state=subprocess.run(['docker','exec',slot['container'],'/opt/android-sdk/platform-tools/adb',
            '-s','emulator-5554','shell','getprop','sys.boot_completed'],capture_output=True,text=True,timeout=5)
    except subprocess.TimeoutExpired:
        return False
    return state.returncode==0 and state.stdout.strip()=='1'

def check_backend(processes):
    if ABORT.is_set():raise RuntimeError('Matrix interrupted; preserving partial checkpoints')
    if any(p.poll() is not None for p in processes):raise RuntimeError('Persistent inference process exited')

def run_world(model,processes,update_progress):
    folder=OUT/model['id'];summary=folder/'androidworld/summary.json'
    if summary.exists() and read(summary)['status']=='completed':
        return {}
    slots=[s for s in world_slots() if s['id'] in PARALLEL['assignment'][model['backend']]]
    exits={}
    for attempt in range(3):
        check_backend(processes)
        result=run(sys.executable,'scripts/gui-benchmarks.py','exec','--','python','-u',
            'benchmarks/recover_world_transport.py','--model-id',model['id'],
            stdout=subprocess.PIPE,text=True)
        print(result.stdout.rstrip(),flush=True)
        workers={};misses={}
        try:
            for slot in slots:
                check_backend(processes)
                if not world_ready(slot):
                    print('WORLD_RESTART',model['id'],slot['id'],flush=True)
                    reboot=subprocess.run([sys.executable,'scripts/gui-benchmarks.py','start'],
                        env={**os.environ,'CAUSALITY_WORLD_SLOT':str(slot['id'])},timeout=630)
                    if reboot.returncode:
                        print('WORLD_SLOT_UNAVAILABLE',model['id'],slot['id'],flush=True);continue
                kind=f'androidworld-slot-{slot["id"]}'
                workers[kind]=(slot,benchmark_worker(model,kind,'run_world_reference.py',slot['id']))
                misses[kind]=0
            while any(p.poll() is None for _,p in workers.values()):
                check_backend(processes)
                for kind,(slot,p) in workers.items():
                    if p.poll() is not None:continue
                    misses[kind]=0 if world_ready(slot) else misses[kind]+1
                    if misses[kind]>=3:
                        print('WORLD_ADB_LOST',model['id'],slot['id'],flush=True)
                        stop_worker(model,kind,p)
                update_progress()
                time.sleep(5)
            exits.update({f'{kind}/attempt-{attempt+1}':p.returncode for kind,(_,p) in workers.items()})
        finally:
            for kind,(_,p) in workers.items():stop_worker(model,kind,p)
        if summary.exists() and read(summary)['status']=='completed':
            return exits
    raise RuntimeError('AndroidWorld incomplete after bounded recovery; inspect worker logs and retained checkpoints')

def run_model(model):
    folder=OUT/model['id'];folder.mkdir(exist_ok=True)
    state={'model_id':model['id'],'stage':'waiting_weights','completed':False}
    final=[folder/x/'summary.json' for x in ('androidworld','androidcontrol')]
    if all(p.exists() and read(p).get('status')=='completed' for p in final):return
    save(folder/'state.json',state)
    while not all(receipt(x).exists() for x in [model,*model.get('auxiliary_files',[])]):
        if ABORT.is_set():return
        time.sleep(5)
    frozen=OUT/'frozen-sources.json'
    if frozen.exists() and any(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest for name,digest in read(frozen).items()):raise RuntimeError('Frozen implementation changed between model conditions')
    if read(ROOT/'config/gui-benchmark-standard.json')!=CONFIG:raise RuntimeError('Matrix settings changed between conditions')
    control=None
    def update_progress():
        progress={kind:read(folder/kind/'summary.json') for kind in ('androidworld','androidcontrol') if (folder/kind/'summary.json').exists()}
        save(folder/'state.json',{**state,'progress':{k:{x:v[x] for x in ('status','attempted_tasks','valid_official_trials','evaluator_errors','expected_tasks','expected_episodes','expected_steps_per_level','levels') if x in v} for k,v in progress.items()}})
    try:
        state['stage']='starting_backend';save(folder/'state.json',state)
        with backend(model) as processes:
            state['stage']='validating_image_input';save(folder/'state.json',state)
            warmup(model);state['stage']='full_benchmarks_running';save(folder/'state.json',state)
            if not final[1].exists() or read(final[1])['status']!='completed':
                control=benchmark_worker(model,'androidcontrol','run_control_reference.py',0)
            try:
                world_error=None
                try:
                    exits=run_world(model,processes,update_progress)
                except RuntimeError as error:
                    print('WORLD_INCOMPLETE',model['id'],str(error),flush=True);world_error=error
                if control is not None:
                    while control.poll() is None:
                        check_backend(processes);update_progress();time.sleep(5)
                    exits={'androidcontrol':control.returncode,**(exits if world_error is None else {})}
                    if control.returncode!=0:raise RuntimeError('AndroidControl worker failed')
                if world_error is not None:raise world_error
            finally:
                if control is not None:stop_worker(model,'androidcontrol',control)
            if not all(p.exists() and read(p).get('status')=='completed' for p in final):raise RuntimeError('Incomplete benchmark coverage')
            save(folder/'execution-status.json',{'worker_exit_codes':exits,'full_coverage':True})
            save(folder/'state.json',{**state,'stage':'completed','completed':True})
    except Exception as error:
        save(folder/'state.json',{**state,'stage':'failed','error':str(error),'completed':False});raise

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--backend-only',choices=[m['id'] for m in CONFIG['models']]);parser.add_argument('--resume-adb-recovery',action='store_true');parser.add_argument('--resume-world-recovery',action='store_true');args=parser.parse_args();OUT.mkdir(exist_ok=True)
    for model in CONFIG['models']:
        if model.get('declared_parameters_billion',float('inf'))>CONFIG['max_model_parameters_billion']:raise RuntimeError('Model exceeds the 8B total parameter limit: '+model['id'])
    if args.backend_only:
        model=next(m for m in CONFIG['models'] if m['id']==args.backend_only)
        with backend(model):
            warmup(model);print('SYNTHETIC_VALIDATION_PASSED',model['id'],flush=True)
        return
    lock=(OUT/'matrix.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    signal.signal(signal.SIGTERM,lambda *_:ABORT.set());signal.signal(signal.SIGINT,lambda *_:ABORT.set())
    if not (OUT/'common/world-ready.json').exists():raise RuntimeError('Fixed official World suite is not prepared')
    if not (OUT/'common/reference-ready.json').exists():raise RuntimeError('Verified author-released Control dataset is not prepared')
    reference=read(OUT/'common/reference-ready.json')
    for name,key in [('reference-features.jsonl','features_sha256'),('reference-labels.jsonl','labels_sha256')]:
        if hashlib.sha256((OUT/'common'/name).read_bytes()).hexdigest()!=reference[key]:raise RuntimeError('Reference inputs or labels changed')
    for name,digest in {'evaluate_android_control.py':'90ab6a56cae771245282c3ebcaf4cb96016d3c7c05072d155c7db91c5545e1f1','android_control.py':'db6996da24b6611051b415f3ac57b389c1f3bfc980e8e9e652e103c7309bacaf'}.items():
        if hashlib.sha256((ROOT/'benchmarks/vendor/infigui_r1'/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('Pinned reference source was modified')
    sources=[ROOT/'benchmarks'/name for name in ('matrix_policy.py','matrix_images.py','matrix_client.py','matrix_matching.py','reference_control_policy.py','reference_control_metrics.py','prepare_reference_control.py','run_world_reference.py','run_control_reference.py','validate_reference_protocol.py','world_parallel.py','serve_matrix.py','validate_matrix_vision.py','run_world_full.py','run_control_full.py','androidworld_runtime.py','androidworld_policy.py','androidworld_policy_v3.py','prepare_full_benchmarks.py','prepare_vision_common.py','androidcontrol_tools.py','requirements.lock','litert-requirements.lock')]+[ROOT/name for name in ('scripts/run-full-matrix.py','scripts/run-standard-matrix.py','scripts/prepare-standard-reference.py','config/gui-benchmark-matrix.json','scripts/world_instances.py','scripts/setup-world-instances.py','scripts/run-androidworld-instance.sh','config/androidworld-parallel.json','scripts/gpu_policy.py','scripts/gpu-policy.sh','scripts/gui-benchmarks.py','scripts/build-benchmark-cuda.sh','scripts/prepare-benchmark-models.py','config/gui-benchmarks.json','config/gui-benchmark-standard.json')]
    sources += [ROOT/'benchmarks/vendor/infigui_r1'/name for name in ('android_control.py','evaluate_android_control.py','provenance.json','LICENSE')]
    sources += [ROOT/'artifacts'/CONFIG['run_id']/'common'/name for name in ('world-ready.json','reference-ready.json')]
    sources.append(ROOT/'benchmarks/recover_world_transport.py')
    frozen={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources};path=OUT/'frozen-sources.json'
    if path.exists() and read(path)!=frozen:
        previous=read(path)
        removed=set(previous)-set(frozen)
        added=set(frozen)-set(previous)
        changed={name for name in previous.keys() & frozen.keys() if previous[name]!=frozen[name]}
        launcher='scripts/run-standard-matrix.py'
        repair='benchmarks/recover_world_transport.py'
        world_runner='benchmarks/run_world_reference.py'
        adb_recovery=args.resume_adb_recovery and added=={repair} and changed=={launcher}
        world_recovery=args.resume_world_recovery and not added and changed=={launcher,repair,world_runner}
        if removed or not (adb_recovery or world_recovery):
            raise RuntimeError('Frozen evaluation source changed; cannot resume with existing scores')
        previous_sources={name:OUT/'provenance'/name for name in changed}
        if any(hashlib.sha256(p.read_bytes()).hexdigest()!=previous[name] for name,p in previous_sources.items()):
            raise RuntimeError('Cannot verify prior evaluation runtime sources')
        history=OUT/('world-recovery' if world_recovery else 'adb-recovery')/'original-provenance'
        history.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,history/path.name)
        for name,p in previous_sources.items():
            target=history/(name if world_recovery else p.name)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(p,target)
    save(path,frozen);save(OUT/'evaluation-config.json',CONFIG);archive=OUT/'provenance';archive.mkdir(exist_ok=True)
    for p in sources:
        target=archive/p.relative_to(ROOT);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,target)
    actual_instances=[]
    for slot in world_slots():
        data=inspect_world(slot);actual_instances.append({**slot,'container_id':data['Id'],'image':data['Image'],'device_requests':data['HostConfig'].get('DeviceRequests'),'memory_limit':data['HostConfig']['Memory'],'nano_cpus':data['HostConfig']['NanoCpus']})
    save(OUT/'environment.json',{'androidworld_commit':subprocess.check_output(['git','-C',str(ROOT/'benchmarks/vendor/android_world'),'rev-parse','HEAD'],text=True).strip(),'llama_cpp_commit':subprocess.check_output(['git','-C',str(ROOT/'third_party/llama.cpp'),'rev-parse','HEAD'],text=True).strip(),'gpu_identities':subprocess.check_output(['nvidia-smi','-i','6,7','--query-gpu=index,uuid,name','--format=csv,noheader'],text=True).strip(),'concurrency':PARALLEL,'androidworld_instances':actual_instances,'timing_note':'Phase 1 sequential results retained byte-for-byte. Phase 2 uses independent emulator containers, dynamic per-task claims and one actor per device. Models, prompts, images, actions, oracle and fixed task params unchanged. Wall times include queue/load contention; not isolated latency.'})
    def lane(models):
        for model in models:
            if ABORT.is_set():break
            try:run_model(model)
            except Exception as error:
                print('MODEL_FAILED',model['id'],str(error),flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(lane,[m for m in CONFIG['models'] if m['backend']==kind]) for kind in ('llama-cpp-cuda','litert-vulkan')]
        for future in futures:future.result()
    states={m['id']:(read(OUT/m['id']/'state.json') if (OUT/m['id']/'state.json').exists() else {'stage':'queued_not_started','completed':False}) for m in CONFIG['models']};errors={m['id']:read(OUT/m['id']/'androidworld/summary.json')['evaluator_errors'] for m in CONFIG['models'] if (OUT/m['id']/'androidworld/summary.json').exists()}
    save(OUT/'summary.json',{'status':('completed_with_errors' if any(errors.values()) else 'completed') if all(x['completed'] for x in states.values()) else 'incomplete','models':states,'evaluator_errors':errors})
    if not all(x['completed'] for x in states.values()):raise SystemExit(1)
if __name__=='__main__':main()
