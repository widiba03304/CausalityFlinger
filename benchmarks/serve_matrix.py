"""Persistent native-action inference: pinned CUDA GGUF or LiteRT on GPU 6/7."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy,require_gpu_container
GPU=apply_gpu_policy()
import argparse,hashlib,json,os,signal,socketserver,threading,time,urllib.request,dataclasses
from matrix_policy import compile_request,parse
from matrix_client import socket_path
from matrix_images import decode_screenshot,qwen_content,gemma_content
ROOT=pathlib.Path(__file__).resolve().parents[1]

def http(url,data=None):
    request=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=300) as response:return json.load(response)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True);parser.add_argument('--http-url',default='http://127.0.0.1:18606');args=parser.parse_args()
    SOCKET=socket_path(args.model_id)
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());out=pathlib.Path(config['storage'])/args.model_id;out.mkdir(exist_ok=True)
    model=next(m for m in config['models'] if m['id']==args.model_id);gen=config['generation'];is_gemma=model['backend']=='litert-vulkan'
    if SOCKET.exists():raise RuntimeError('Another matrix backend owns the socket')
    model_path=pathlib.Path(model.get('existing_path',str(pathlib.Path(config['storage']).parent/'model-cache'/model['filename'])))
    if model_path.stat().st_size!=model['bytes']:raise RuntimeError('Weight size mismatch')
    receipt=pathlib.Path(config['storage']).parent/'model-cache'/(args.model_id+'.verified.json')
    if not receipt.exists() or json.loads(receipt.read_text())['sha256']!=model['sha256']:raise RuntimeError('Missing verified pinned weight receipt')
    stop=False;lock=threading.Lock();engine=None;began=time.monotonic()
    def stopping(*_):
        nonlocal stop
        stop=True
    signal.signal(signal.SIGTERM,stopping);signal.signal(signal.SIGINT,stopping)
    if is_gemma:
        state=require_gpu_container()
        if state['physical_devices']!='7':raise RuntimeError('Gemma requires the dedicated physical GPU 7 container')
        import litert_lm as lm
        vision_backend=lm.Backend.GPU() if model.get('vision_encoder_backend')=='gpu' else lm.Backend.CPU()
        engine=lm.Engine(str(model_path),backend=lm.Backend.GPU(),vision_backend=vision_backend,max_num_images=1,max_num_tokens=gen['context_tokens'],enable_speculative_decoding=False,cache_dir=str(ROOT/'benchmarks/runtime/litert-nvidia-cache'),enable_benchmark=True)
    else:
        if GPU['physical_devices']!='6':raise RuntimeError('CUDA model launcher must select physical GPU 6 only')
        if http(args.http_url+'/health').get('status')!='ok':raise RuntimeError('CUDA server is not ready')
    info={'status':'ready','model':model,'backend':model['backend'],'gpu_policy':GPU,'physical_gpu':7 if is_gemma else 6,'cuda_runtime_ordinal':0,'pid':os.getpid(),'model_load_count':1,'startup_ms':round((time.monotonic()-began)*1000,2),'generation':gen,'input_mode':config['input_mode'],'image_required':True,'vision_encoder_backend':model.get('vision_encoder_backend','cuda_mmproj'),'completion':'actor_status_immediate','extra_completion_model_calls':0,'source_sha256':{name:hashlib.sha256((ROOT/'benchmarks'/name).read_bytes()).hexdigest() for name in ('matrix_policy.py','matrix_images.py','serve_matrix.py')}}
    (out/'inference-server.json').write_text(json.dumps(info,indent=2)+'\n');print(json.dumps(info),flush=True)
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            reply={};started=time.monotonic()
            try:
                request=json.loads(self.rfile.readline(8*1024*1024));reply['id']=request['id']
                if request['model_id']!=args.model_id:raise RuntimeError('Wrong matrix model requested')
                image_bytes,image_info=decode_screenshot(request.get('image'),request['observation'])
                reply['image_input']={**image_info,'count':1,'api_content_type':'Content.ImageBytes' if is_gemma else 'image_url/data:image/png;base64'}
                def run():
                    tokenizer=engine.tokenize if is_gemma else lambda text:http(args.http_url+'/tokenize',{'content':text,'add_special':False})['tokens']
                    probe=request.get('purpose')=='vision_probe'
                    reference_control=request.get('purpose')=='reference_control'
                    if probe:
                        compiled={'system':'Inspect the attached image. Return one JSON object containing the color of the large square in the center. Do not infer the answer from text.','user':'What color is the square? Return {"color":"color name"}.','schema':{'type':'object','properties':{'color':{'type':'string','maxLength':32}},'required':['color'],'additionalProperties':False},'omitted_elements':0}
                    elif reference_control:
                        from reference_control_policy import compile_request as reference_compile
                        compiled=reference_compile(request,tokenizer)
                    else:compiled=compile_request(request,tokenizer)
                    reply['prompt']={k:compiled[k] for k in ('system','user')};reply['omitted_elements']=compiled['omitted_elements']
                    label=None
                    if compiled.get('version'):
                        from agent_core import screen_label
                        reply['agent_core']=compiled['version'];label=screen_label(0)
                    if is_gemma:
                        with engine.create_conversation(system_message=compiled['system'],sampler_config=lm.SamplerConfig(top_k=1,top_p=1.,temperature=0.,seed=0),thinking_config=lm.ThinkingConfig(False,0),max_output_tokens=gen['output_tokens'],enable_speculative_decoding=False,constrained_decoding_config=lm.ConstrainedDecodingConfig(enable=True,provider=lm.LiteRtLmConstraintProviderType.LL_GUIDANCE)) as conversation:
                            contents=(gemma_content(lm,compiled['user'],image_bytes) if label is None else
                                      lm.Contents.of(lm.Content.Text(label),lm.Content.ImageBytes(image_bytes),lm.Content.Text(compiled['user'])))
                            response=conversation.send_message(contents,response_format=lm.ResponseFormat.json(compiled['schema']))
                            raw=str(response);reply['runtime_measurements']=dataclasses.asdict(conversation.get_benchmark_info())
                    else:
                        contents=qwen_content(compiled['user'],request['image'])
                        if label is not None:contents.insert(0,{'type':'text','text':label})
                        response=http(args.http_url+'/v1/chat/completions',{'model':args.model_id,'messages':[{'role':'system','content':compiled['system']},{'role':'user','content':contents}],
                            'temperature':0,'top_p':1.,'top_k':1,'seed':0,'max_tokens':gen['output_tokens'],'chat_template_kwargs':{'enable_thinking':False},
                            'response_format':{'type':'json_schema','json_schema':{'name':'android_action','strict':True,'schema':compiled['schema']}}})
                        if response.get('model') not in (None,args.model_id):raise RuntimeError('CUDA server returned wrong model alias')
                        raw=response['choices'][0]['message']['content'];reply['usage']=response.get('usage');reply['finish_reason']=response['choices'][0].get('finish_reason')
                    reply['raw_response']=raw
                    if probe:
                        value=json.loads(raw)
                        if not isinstance(value,dict) or set(value)!={'color'} or not isinstance(value['color'],str):raise ValueError('Invalid vision probe response')
                        reply['vision_probe']=value
                    elif reference_control:
                        from reference_control_policy import parse as reference_parse
                        reply['action']=reference_parse(raw)
                    else:reply['action']=parse(raw,compiled,request['observation'])
                    reply['status']='ok'
                if is_gemma:
                    with lock:run()
                else:run()
            except Exception as error:reply.update(status='error',error_type=type(error).__name__,error=str(error))
            reply.update(wall_ms=round((time.monotonic()-started)*1000,2),model_id=args.model_id,model_sha256=model['sha256'],quantization=model['quantization'],gpu_policy=GPU,model_load_count=1,extra_completion_model_calls=0)
            try:self.wfile.write(json.dumps(reply,ensure_ascii=False).encode()+b'\n')
            except BrokenPipeError:pass
    class Server(socketserver.ThreadingUnixStreamServer):daemon_threads=True
    try:
        with Server(str(SOCKET),Handler) as server:
            os.chmod(SOCKET,0o600);server.timeout=1
            while not stop:server.handle_request()
    finally:
        SOCKET.unlink(missing_ok=True)
        if engine:engine.close()
if __name__=='__main__':main()
