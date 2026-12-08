"""Audit every cached image and rebuild mismatched observations from raw records."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import collections,hashlib,json
from matrix_images import png_dimensions
ROOT=pathlib.Path(__file__).resolve().parents[1]

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        while block:=stream.read(8*1024*1024):h.update(block)
    return h.hexdigest()

def main():
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());source=pathlib.Path(config['prepared_common']);out=pathlib.Path(config['storage'])/'common';out.mkdir(exist_ok=True)
    if (out/'ready.json').exists():print('Already audited and ready');return
    manifest=json.loads((source/'androidcontrol-selection.json').read_text());world=json.loads((source/'androidworld-selection.json').read_text())
    if manifest['episodes']!=1543 or manifest['steps_per_level']!=8444 or world['constructor_roundtrip_validated']!=116:raise RuntimeError('Not the complete validated benchmark')
    original=source/'androidcontrol-features.jsonl'
    if sha(original)!=manifest['features_sha256'] or sha(source/'androidcontrol-labels.jsonl')!=manifest['labels_sha256']:raise RuntimeError('Source dataset hash changed')
    bad={};sizes=collections.Counter();count=0
    with original.open() as stream:
        for line in stream:
            feature=json.loads(line);obs=feature['observation'];image=pathlib.Path(feature['screenshot'])
            with image.open('rb') as f:size=png_dimensions(f.read(24))
            sizes[str(size)]+=1;count+=1
            if size!=(obs['width'],obs['height']):bad[(feature['episode_id'],feature['step'])]={'feature':feature,'actual':size}
    if count!=8444:raise RuntimeError('Incomplete image audit')
    print('ALL_IMAGES_AUDITED',count,'mismatches',list(bad),flush=True)
    repaired={};audit=[]
    if bad:
        from androidcontrol_tools import records,decoded_steps
        from androidworld_policy import observe
        from androidworld_policy_v3 import decorate
        wanted={key[0] for key in bad}
        for episode_id,fields in records('test',None,require_all_shards=True):
            if episode_id not in wanted:continue
            for row,png in decoded_steps(episode_id,fields,'high'):
                key=(episode_id,row['step'])
                if key not in bad:continue
                old=bad[key]['feature'];forest=row['accessibility_forest']
                if hashlib.sha256(png).hexdigest()!=sha(pathlib.Path(old['screenshot'])):raise RuntimeError('Cached image differs from official raw record')
                obs=decorate(observe(forest,row['screen_width'],row['screen_height'],old['observation']['observation_id']),forest)
                if obs['elements']!=old['observation']['elements']:raise RuntimeError('Cached tree differs from official raw forest')
                repaired[key]={**old,'observation':obs}
                audit.append({'episode_id':episode_id,'step':row['step'],'recorded_size':[row['recorded_screen_width'],row['recorded_screen_height']],'actual_size':[row['screen_width'],row['screen_height']],'old_context':old['observation']['context'],'new_context':obs['context'],'image_and_elements_unchanged':True})
            if set(repaired)==set(bad):break
    if set(repaired)!=set(bad):raise RuntimeError('Missing raw evidence for geometry repair')
    dest=out/'androidcontrol-features.jsonl'
    with original.open() as first,dest.with_suffix('.part').open('w') as second:
        for line in first:
            feature=json.loads(line);key=(feature['episode_id'],feature['step'])
            second.write(json.dumps(repaired[key],ensure_ascii=False,separators=(',',':'))+'\n' if key in repaired else line)
    dest.with_suffix('.part').replace(dest)
    for name in ('androidworld-selection.json','androidworld-params.pkl','androidcontrol-labels.jsonl','screenshots'):
        path=out/name
        if not path.exists():path.symlink_to((source/name).resolve())
    manifest.update(features_sha256=sha(dest),source_features_sha256=manifest['features_sha256'],image_dimensions_audited=count,geometry_repairs=audit,source_common=str(source),labels_unchanged=True)
    (out/'androidcontrol-selection.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (out/'ready.json').write_text(json.dumps({'status':'ready','androidworld_tasks':116,'androidcontrol_episodes':1543,'androidcontrol_steps_per_level':8444,'image_dimensions_audited':count,'geometry_repairs':len(audit),'no_predictions_reused':True},indent=2)+'\n')
    print('COMPLETE_DATASET_READY',audit,flush=True)
if __name__=='__main__':main()
