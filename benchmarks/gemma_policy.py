"""Production accessibility-only policy adapter; never receives evaluator labels."""

import sys as _gpu_sys, pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/"scripts"))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import json, pathlib, socket, time, uuid

ROOT=pathlib.Path(__file__).resolve().parents[1]
SOCKET=ROOT/'benchmarks/runtime/gemma.sock'

def infer(observation,goal,history):
    request={'id':uuid.uuid4().hex,'observation':observation,'goal':goal,'history':history[-8:]}
    began=time.monotonic()
    with socket.socket(socket.AF_UNIX) as stream:
        stream.settimeout(180);stream.connect(str(SOCKET));stream.sendall(json.dumps(request,ensure_ascii=False).encode()+b'\n')
        raw=stream.makefile('rb').readline(2*1024*1024+1)
    reply=json.loads(raw)
    if reply.get('id')!=request['id']:raise RuntimeError('Inference response ID mismatch')
    reply['host_wall_ms']=round((time.monotonic()-began)*1000,2)
    return reply

def completion_score(oracle,reply,episode_terminated):
    """An inference error terminates control flow, but cannot declare completion."""
    valid=episode_terminated and reply.get('status')=='ok' and reply.get('decision',{}).get('action') in ('DONE','STOP')
    return float(oracle) if valid else 0.0

def observation(forest,width,height,observation_id):
    windows=forest.get('windows',[])
    # Observe the active window, including system permission/quick-settings UI.
    active=[w for w in windows if w.get('window_type')!='TYPE_INPUT_METHOD' and w.get('is_active')]
    if not active:active=[w for w in windows if w.get('window_type')!='TYPE_INPUT_METHOD' and w.get('is_focused')]
    if not active:active=[w for w in windows if w.get('window_type')=='TYPE_APPLICATION'][:1]
    chosen=active+[w for w in windows if w.get('window_type')=='TYPE_INPUT_METHOD']
    elements=[];total=0;package=''
    for wi,window in enumerate(chosen):
        nodes=window.get('tree',{}).get('nodes',[]);total+=len(nodes)
        parents={int(child):int(n.get('unique_id',0)) for n in nodes for child in n.get('child_ids',[])}
        for node in nodes:
            if len(elements)>=128:continue
            uid=int(node.get('unique_id',0));bounds=node.get('bounds_in_screen',{})
            ids={int(a['id']) for a in node.get('actions',[])}
            actions=[]
            if 16 in ids:actions.append('CLICK')
            if 4096 in ids or 16908346 in ids:actions.append('SCROLL_FORWARD')
            if 8192 in ids or 16908344 in ids:actions.append('SCROLL_BACKWARD')
            prefix=f'w{wi}n';package=package or node.get('package_name','')
            elements.append({'element_id':prefix+str(uid),'parent_id':prefix+str(parents[uid]) if uid in parents else '',
                'package_name':node.get('package_name',''),'class_name':node.get('class_name',''),
                'text':node.get('text',''),'content_description':node.get('content_description',''),'resource_id':node.get('view_id_resource_name',''),
                **{k:int(bounds.get(k,0)) for k in ('left','top','right','bottom')},
                'visible':node.get('is_visible_to_user',False),'enabled':node.get('is_enabled',False),
                'clickable':node.get('is_clickable',False),'scrollable':node.get('is_scrollable',False),
                'checked':node.get('is_checked',False),'selected':node.get('is_selected',False),'password':node.get('is_password',False),'actions':actions})
    return {'observation_id':observation_id,'package_name':package,'width':width,'height':height,'elements':elements,'truncated':total>128,'source_nodes':total}

def target(reply,obs):
    element_id=reply.get('decision',{}).get('element_id')
    return next((e for e in obs['elements'] if e['element_id']==element_id),None)

def label(node,obs):
    ids={node['element_id']};values=[]
    for _ in range(128):
        extra={e['element_id'] for e in obs['elements'] if e['parent_id'] in ids}
        if extra<=ids:break
        ids|=extra
    for e in obs['elements']:
        if e['element_id'] in ids:
            values.extend(v for v in (e['text'],e['content_description']) if v)
    return ' | '.join(dict.fromkeys(values))[:220]
