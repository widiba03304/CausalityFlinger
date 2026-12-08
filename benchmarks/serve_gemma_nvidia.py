"""Persistent NVIDIA LiteRT-LM engine with the unmodified production Java policy compiler."""
import sys as _gpu_sys,pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import require_gpu_container
GPU=require_gpu_container()
import argparse,dataclasses,hashlib,json,os,pathlib,signal,socketserver,subprocess,time
import litert_lm as lm
from androidworld_policy import POLICY as WORLD_POLICY, compile_request as compile_world, parse as parse_world
from androidworld_policy_v3 import POLICY as WORLD_V3, compile_request as compile_v3, parse as parse_v3

ROOT=pathlib.Path(__file__).resolve().parents[1]
SOCKET=ROOT/'benchmarks/runtime/gemma.sock'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=pathlib.Path,required=True);args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    if SOCKET.exists():raise RuntimeError('Inference socket already exists; inspect the existing server before restarting')
    model=ROOT/'downloads/models/gemma-4-E2B-it.litertlm';lock=json.loads((ROOT/'config/litert-lm.json').read_text())['model']
    source_hashes={name:hashlib.sha256((ROOT/'benchmarks'/name).read_bytes()).hexdigest() for name in ('serve_gemma_nvidia.py','androidworld_policy.py','androidworld_policy_v3.py')}
    if model.stat().st_size!=lock['bytes'] or hashlib.file_digest(model.open('rb'),'sha256').hexdigest()!=lock['sha256']:raise RuntimeError('Pinned model hash mismatch')
    java=subprocess.Popen(['java','-cp',str(ROOT/'benchmarks/runtime/prompt/classes'),'com.causalityflinger.agent.BenchmarkPrompt'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
    def compile_prompt(request):
        java.stdin.write(json.dumps(request,ensure_ascii=False)+'\n');java.stdin.flush()
        raw=java.stdout.readline()
        if not raw:raise RuntimeError('Production prompt compiler exited')
        return json.loads(raw)
    stop=False
    def stopping(*_):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGTERM,stopping);signal.signal(signal.SIGINT,stopping)
    lm.set_min_log_severity(lm.LogSeverity.INFO);began=time.monotonic()
    try:
        with lm.Engine(str(model),backend=lm.Backend.GPU(),max_num_tokens=2048,enable_speculative_decoding=False,
            cache_dir=str(ROOT/'benchmarks/runtime/litert-nvidia-cache'),enable_benchmark=True) as engine:
            info={'status':'ready','backend':'NVIDIA WebGPU/Vulkan','gpu_policy':GPU,'runtime_version':'0.18.1','model_sha256':lock['sha256'],
                'startup_ms':round((time.monotonic()-began)*1000,2),'pid':os.getpid(),'model_load_count':1,'pixel_used':False,
                'compiler':'legacy: unmodified production Java; androidworld-v2: versioned host policy contract',
                'supported_policies':['legacy-production',WORLD_POLICY,WORLD_V3],'max_context_tokens':2048,'source_hashes':source_hashes}
            (args.output/'inference-server.json').write_text(json.dumps(info,indent=2)+'\n')
            print(json.dumps(info),flush=True)
            class Handler(socketserver.StreamRequestHandler):
                def handle(self):
                    reply={};started=time.monotonic()
                    try:
                        request=json.loads(self.rfile.readline(1024*1024+1));reply['id']=request['id']
                        v3=request.get('policy')==WORLD_V3
                        world=request.get('policy') in (WORLD_POLICY,WORLD_V3)
                        compiled=compile_v3(request,engine.tokenize) if v3 else (compile_world(request,engine.tokenize) if world else compile_prompt(request))
                        if compiled['status']!='ok':reply.update(compiled)
                        else:
                            reply['prompt']={k:compiled[k] for k in ('system','user')};raws=[];measurements=[]
                            reply['raw_responses']=raws;reply['runtime_measurements']=measurements
                            output_tokens=96 if v3 else 48
                            for attempt in range(1 if v3 else 2):
                                constrained=v3 or bool(attempt)
                                with engine.create_conversation(system_message=compiled['system'],sampler_config=lm.SamplerConfig(top_k=1,top_p=1.,temperature=0.,seed=0),
                                    thinking_config=lm.ThinkingConfig(False,0),max_output_tokens=output_tokens,enable_speculative_decoding=False,
                                    constrained_decoding_config=lm.ConstrainedDecodingConfig(enable=constrained,provider=lm.LiteRtLmConstraintProviderType.LL_GUIDANCE if constrained else None)) as c:
                                    raw=str(c.send_message(compiled['user'],thinking_config=lm.ThinkingConfig(False,0),max_output_tokens=output_tokens,
                                        response_format=lm.ResponseFormat.regex(compiled['regex']) if constrained else None))
                                    raws.append(raw);measurements.append(dataclasses.asdict(c.get_benchmark_info()))
                                if world:
                                    try:
                                        value=(parse_v3 if v3 else parse_world)(raw,compiled['payload'])
                                        field={'verify':'verification','requirements':'requirements'}.get(request.get('phase'),'decision') if v3 else 'decision'
                                        parsed={'status':'ok',field:value}
                                    except (ValueError,TypeError,KeyError):parsed={'status':'error','error_type':'InvalidWorldDecision'}
                                else:parsed=compile_prompt({**request,'raw':raw})
                                if parsed['status']=='ok':break
                            reply.update(status=parsed['status'],raw_responses=raws,format_retries=len(raws)-1,runtime_measurements=measurements)
                            if parsed['status']=='ok':
                                for key in ('decision','verification','requirements'):
                                    if key in parsed:reply[key]=parsed[key]
                            else:reply.update(error_code='INVALID_DECISION',error_type=parsed.get('error_type'))
                            if world:
                                reply['policy']=WORLD_V3 if v3 else WORLD_POLICY
                                reply['prompt_input_tokens_untemplated']=len(engine.tokenize(compiled['system']+'\n'+compiled['user']))
                                if v3:reply.update(phase=request.get('phase','act'),generation_settings={'max_output_tokens':96,'constrained_from_first_token':True,'semantic_regeneration':False},omitted_targets=compiled['omitted_targets'])
                    except Exception as error:
                        reply.update(status='error',error_type=type(error).__name__,error=str(error))
                    reply.update(server_wall_ms=round((time.monotonic()-started)*1000,2),backend='NVIDIA WebGPU/Vulkan',model_sha256=lock['sha256'],gpu_policy=GPU,model_load_count=1)
                    self.wfile.write(json.dumps(reply,ensure_ascii=False).encode()+b'\n')
            with socketserver.UnixStreamServer(str(SOCKET),Handler) as server:
                os.chmod(SOCKET,0o600);server.timeout=1
                while not stop:server.handle_request()
    finally:
        SOCKET.unlink(missing_ok=True);java.terminate();java.wait(timeout=10)

if __name__=='__main__':main()
