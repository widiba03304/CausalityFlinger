"""Inference-only request whitelist: evaluator labels never enter this interface."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import json,socket,uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
def socket_path(model_id):
    if not model_id or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-._' for c in model_id):raise ValueError('Invalid model id')
    return ROOT/'benchmarks/runtime'/('matrix-'+model_id+'.sock')
class BackendUnavailable(RuntimeError):pass
def infer(model_id,observation,goal,history=(),apps=(),feedback=None,screenshot=None,purpose='act'):
    request={'id':uuid.uuid4().hex,'model_id':model_id,'observation':observation,'goal':goal,'history':list(history),'apps':list(apps),'feedback':feedback or {}}
    request['purpose']=purpose
    if screenshot is not None:
        from matrix_images import encode_screenshot
        config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text())
        request['image']=encode_screenshot(screenshot,observation,config.get('vision',{}).get('max_long_edge',1280),
                                           shared=bool((feedback or {}).get('agent_core')))
    try:
        with socket.socket(socket.AF_UNIX) as stream:
            stream.settimeout(600);stream.connect(str(socket_path(model_id)));stream.sendall(json.dumps(request,ensure_ascii=False).encode()+b'\n')
            reply=json.loads(stream.makefile('rb').readline(16*1024*1024))
        if reply.get('id')!=request['id'] or reply.get('model_id')!=model_id:raise ValueError('Inference identity mismatch')
    except (OSError,ValueError) as error:raise BackendUnavailable(str(error)) from error
    if reply.get('status')=='error' and reply.get('error_type') in ('URLError','HTTPError','ConnectionRefusedError','TimeoutError'):raise BackendUnavailable(reply.get('error','Backend unavailable'))
    return reply
