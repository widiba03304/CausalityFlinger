#!/usr/bin/env python3
"""Fetch only pinned matrix weights into the project-owned external cache."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import concurrent.futures,hashlib,json,pathlib,time,urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]
def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        while block:=stream.read(8*1024*1024):digest.update(block)
    return digest.hexdigest()
def main():
    config=json.loads((ROOT/'config/gui-benchmark-matrix.json').read_text());out=pathlib.Path(config['storage']);dest=out.parent/'model-cache';dest.mkdir(exist_ok=True)
    def fetch(model):
        path=pathlib.Path(model.get('existing_path',dest/model.get('cache_filename',model['filename'])));receipt=dest/(model['id']+'.verified.json')
        if path.exists() and receipt.exists() and json.loads(receipt.read_text()).get('sha256')==model['sha256'] and path.stat().st_size==model['bytes']:return model['id'],str(path)
        if not path.exists():
            part=path.with_suffix('.part');url=f"https://huggingface.co/{model['repository']}/resolve/{model['revision']}/{model['filename']}"
            for attempt in range(5):
                try:
                    offset=part.stat().st_size if part.exists() else 0
                    if offset<model['bytes']:
                        request=urllib.request.Request(url,headers={'Range':f'bytes={offset}-'} if offset else {})
                        with urllib.request.urlopen(request,timeout=90) as response:
                            if offset and response.status!=206:offset=0
                            with part.open('ab' if offset else 'wb') as stream:
                                while data:=response.read(8*1024*1024):stream.write(data)
                    if part.stat().st_size!=model['bytes']:raise RuntimeError('Incomplete weight file')
                    if sha(part)!=model['sha256']:raise RuntimeError('Weight hash mismatch; preserving partial for inspection')
                    part.replace(path);break
                except Exception:
                    if attempt==4:raise
                    time.sleep(2**attempt)
        if path.stat().st_size!=model['bytes'] or sha(path)!=model['sha256']:raise RuntimeError('Existing weight mismatch '+str(path))
        receipt.write_text(json.dumps({**model,'path':str(path)},indent=2)+'\n');return model['id'],str(path)
    files={}
    for model in config['models']:
        files[model['id']]=model
        for auxiliary in model.get('auxiliary_files',[]):files[auxiliary['id']]=auxiliary
    # Warm/cache small projectors and already-present weights before large downloads.
    pending=sorted(files.values(),key=lambda m:(not bool(m.get('existing_path')),m['bytes']))
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(fetch,pending):print(*result,flush=True)
    (out/'models-ready.json').write_text(json.dumps({'status':'ready','models':len(config['models'])},indent=2)+'\n')
if __name__=='__main__':main()
