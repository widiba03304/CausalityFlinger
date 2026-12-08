"""Explicit action scoring; relaxed boxes are a documented D.3-inspired metric."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
def canonical(action,obs):
    p={k:v for k,v in action.items() if not k.startswith('_')}
    if p['action_type']=='status':return {'action_type':'terminate','goal_status':'successful' if p['goal_status']=='complete' else 'infeasible'}
    if '_element_id' in action:
        e=next(e for e in obs['elements'] if e['element_id']==action['_element_id']);p.pop('index',None)
        if p['action_type'] in ('click','long_press','double_tap','input_text'):p.update(x=(e['left']+e['right'])//2,y=(e['top']+e['bottom'])//2)
    return p
def score(reply,obs,reference):
    if reply.get('status')!='ok':return {'exact_correct':False,'relaxed_correct':False,'reason':'inference_error'}
    p=canonical(reply['action'],obs);kind=reference['action_type'];normal=lambda s:s.strip().casefold()
    exact=p.get('action_type')==kind and all(p.get(k)==v for k,v in reference.items() if k not in ('index',))
    box=None;equivalence=False
    if kind in ('click','long_press','input_text') and 'x' in reference and 'y' in reference:
        candidates=[e for e in obs['elements'] if e['visible'] and (e['clickable'] or e['long_clickable'] or e['editable'] or 16 in e['action_ids']) and e['left']<=reference['x']<e['right'] and e['top']<=reference['y']<e['bottom']]
        if candidates:box=min(candidates,key=lambda e:(e['right']-e['left'])*(e['bottom']-e['top']))
    relaxed=exact
    if p['action_type']==kind:
        if kind in ('click','long_press') and box:relaxed=box['left']<=p.get('x',-1)<box['right'] and box['top']<=p.get('y',-1)<box['bottom']
        elif kind=='input_text':relaxed=p.get('text')==reference.get('text') and (not box or box['left']<=p.get('x',-1)<box['right'] and box['top']<=p.get('y',-1)<box['bottom'])
        elif kind=='open_app':relaxed=normal(p.get('app_name',''))==normal(reference.get('app_name',''))
    if p['action_type']=='click' and kind in ('open_app','navigate_back'):
        nodes=[e for e in obs['elements'] if e['visible'] and e['left']<=p['x']<e['right'] and e['top']<=p['y']<e['bottom']]
        labels={normal(e[k]) for e in nodes for k in ('text','content_description') if e[k]}
        equivalence=normal(reference.get('app_name','')) in labels if kind=='open_app' else 'back' in labels
    if kind=='click' and p['action_type'] in ('open_app','navigate_back') and box:
        labels={normal(box[k]) for k in ('text','content_description') if box[k]}
        equivalence=normal(p.get('app_name','')) in labels if p['action_type']=='open_app' else 'back' in labels
    return {'predicted':p,'exact_correct':bool(exact),'relaxed_correct':bool(relaxed or equivalence),'equivalence':bool(equivalence),'reference_bbox':{k:box[k] for k in ('left','top','right','bottom')} if box else None,'reason':'exact_or_bbox_and_explicit_equivalence'}
