"""Audit the entire released reference test set and retain its exact labels/history."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib,json,time
from PIL import Image
from reference_control_policy import user_message
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    config=json.loads((ROOT/'config/gui-benchmark-standard.json').read_text());base=pathlib.Path('/var/tmp/causalityflinger-benchmarks-1024/androidcontrol-reference');out=pathlib.Path(config['storage'])/'common';out.mkdir(exist_ok=True)
    while not (base/'ready.json').exists():time.sleep(5)
    data=base/'data';episodes=json.loads((data/'android_control_test.json').read_text());official=set(json.loads((base.parent/'androidcontrol/splits.json').read_text())['test'])
    if len(episodes)!=1543 or {e['episode']['episode_id'] for e in episodes}!=set(map(int,official)):raise RuntimeError('Released reference split differs from entire official test')
    feature=out/'reference-features.jsonl';labels=out/'reference-labels.jsonl';count=0;resized=[]
    with feature.with_suffix('.part').open('w') as f,labels.with_suffix('.part').open('w') as g:
        for entry in episodes:
            ep=entry['episode'];eid=ep['episode_id'];steps=len(entry['step_check_pams'])
            if not steps==len(entry['step_pams'])==len(ep['step_instructions'])==len(ep['screenshot_paths'])-1:raise RuntimeError('Reference alignment error')
            for step in range(steps):
                image=data/ep['screenshot_paths'][step];size=(entry['width'],entry['height'])
                with Image.open(image) as png:
                    if png.size!=size:
                        # Match upstream _process_image_worker: resize to the
                        # declared dimensions instead of inventing rotated labels.
                        target=out/'reference-canonical-images'/str(eid)/f'{step:03d}.png';target.parent.mkdir(parents=True,exist_ok=True);png.resize(size).save(target);resized.append({'episode_id':eid,'step':step,'source_size':png.size,'declared_size':size});image=target
                item={'episode_id':eid,'step':step,'screenshot':str(image),'width':size[0],'height':size[1],'high':user_message(entry,step,'high'),'low':user_message(entry,step,'low')}
                f.write(json.dumps(item,ensure_ascii=False)+'\n');g.write(json.dumps({'episode_id':eid,'step':step,'reference':entry['step_check_pams'][step]},ensure_ascii=False)+'\n');count+=1
    if count!=8444:raise RuntimeError('Unexpected released reference step count')
    feature.with_suffix('.part').replace(feature);labels.with_suffix('.part').replace(labels)
    def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
    (out/'reference-ready.json').write_text(json.dumps({'status':'ready','episodes':len(episodes),'steps_per_level':count,'levels':['high','low'],'no_sampling':True,'features_sha256':sha(feature),'labels_sha256':sha(labels),'author_release':json.loads((base/'ready.json').read_text()),'image_resize_matches_upstream':resized,'scorer':'unmodified InfiGUI-R1 evaluate_android_control_action','original_androidcontrol_paper_identical':False},indent=2)+'\n')
    print('REFERENCE_CONTROL_READY',len(episodes),count,flush=True)
if __name__=='__main__':main()
