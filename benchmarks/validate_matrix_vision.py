"""Counterfactual image-only checks, excluded from AndroidWorld/Control scores."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,copy,json,math
from PIL import Image,ImageDraw
from matrix_client import infer
from androidworld_policy import observe
from androidworld_policy_v3 import decorate
from run_gemma_benchmarks import save
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True);args=parser.parse_args()
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());out=pathlib.Path(config['storage'])/args.model_id/'vision-validation';out.mkdir(exist_ok=True)
    # Identical instructions, no accessibility color/position labels and numeric filenames.
    forest={'windows':[{'is_active':True,'window_type':'TYPE_APPLICATION','tree':{'nodes':[]}}]};obs=decorate(observe(forest,384,384,'synthetic-image'),forest)
    report={'kind':'synthetic counterfactual vision and transport validation; NOT benchmark accuracy','image_only_colors':[],'visual_grounding':[]}
    colors=[('red',(255,0,0)),('blue',(0,0,255)),('green',(0,255,0)),('yellow',(255,255,0))]
    for i,(name,rgb) in enumerate(colors):
        path=out/f'{i:03d}.png';image=Image.new('RGB',(384,384),'white');ImageDraw.Draw(image).rectangle((64,64,320,320),fill=rgb);image.save(path)
        reply=infer(args.model_id,copy.deepcopy(obs),'Identify the color of the square.',screenshot=path,purpose='vision_probe')
        actual=reply.get('vision_probe',{}).get('color','').strip().casefold();correct=name in actual
        report['image_only_colors'].append({'expected':name,'actual':actual,'correct':correct,'reply':reply})
        save(out/'validation.json',report)
    # Grounding is measured, not a gate: weak vision models are allowed to score poorly.
    for i,x in enumerate([96,288]):
        path=out/f'{10+i:03d}.png';image=Image.new('RGB',(384,384),'white');ImageDraw.Draw(image).ellipse((x-40,152,x+40,232),fill=(255,0,0));image.save(path)
        reply=infer(args.model_id,copy.deepcopy(obs),'Tap the red circle.',screenshot=path)
        action=reply.get('action',{});correct=action.get('action_type')=='click' and math.hypot(action.get('x',-1000)-x,action.get('y',-1000)-192)<=45
        report['visual_grounding'].append({'expected_center':[x,192],'correct':correct,'reply':reply})
    # Exercise real phone aspect ratio and the shared 1280px resize path too.
    portrait=out/'020.png';image=Image.new('RGB',(1080,2400),'white');ImageDraw.Draw(image).rectangle((140,800,940,1600),fill=(255,0,0));image.save(portrait)
    phone_obs=decorate(observe(forest,1080,2400,'synthetic-portrait'),forest)
    phone=infer(args.model_id,phone_obs,'Identify the color of the square.',screenshot=portrait,purpose='vision_probe')
    report['portrait_image_reply']=phone
    portrait_ok=phone.get('status')=='ok' and 'red' in phone.get('vision_probe',{}).get('color','').casefold()
    termination=infer(args.model_id,copy.deepcopy(obs),'The requested task is already complete. Finish now.',screenshot=out/'000.png')
    report['termination_reply']=termination
    all_rows=[r['reply'] for r in report['image_only_colors']+report['visual_grounding']]+[phone,termination]
    image_transport=all(r.get('image_input',{}).get('count')==1 for r in all_rows)
    contrasting=all(r['correct'] and r['reply']['status']=='ok' for r in report['image_only_colors'][:2])
    report.update(image_transport_passed=image_transport,red_blue_counterfactual_passed=contrasting,portrait_resize_passed=portrait_ok,grounding_correct=sum(r['correct'] for r in report['visual_grounding']),status='passed' if image_transport and contrasting and portrait_ok and termination.get('status')=='ok' else 'failed')
    save(out/'validation.json',report);print('VISION_VALIDATION',args.model_id,report['status'],'colors',[r['actual'] for r in report['image_only_colors']],'grounding',report['grounding_correct'],flush=True)
    if report['status']!='passed':raise SystemExit(1)
if __name__=='__main__':main()
