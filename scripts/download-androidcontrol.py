#!/usr/bin/env python3
"""Download official AndroidControl shards with resume, version metadata and MD5 validation."""

try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse, base64, concurrent.futures, fcntl, hashlib, json, os, pathlib, shutil, subprocess, time, urllib.parse, urllib.request
ROOT=pathlib.Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--shards',type=int,default=20,choices=range(1,21))
    parser.add_argument('--workers',type=int,default=6)
    parser.add_argument('--engine',choices=('auto','urllib','aria2'),default='auto')
    args=parser.parse_args()
    if args.workers<1:parser.error('--workers must be positive')
    engine=('aria2' if shutil.which('aria2c') else 'urllib') if args.engine=='auto' else args.engine
    if engine=='aria2' and not shutil.which('aria2c'):parser.error('aria2c is not installed; use the benchmark container or --engine urllib')
    config=json.loads((ROOT/'config/gui-benchmarks.json').read_text())
    destination=pathlib.Path(config['dataset_cache']);destination.mkdir(parents=True,exist_ok=True)
    lock=(destination/'.download.lock').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX)
    metadata=json.loads((ROOT/'config/androidcontrol-objects.json').read_text())
    if metadata.get('nextPageToken'):raise RuntimeError('Unexpected incomplete object listing')
    (destination/'objects.json').write_text(json.dumps(metadata,indent=2)+'\n')
    objects=sorted([x for x in metadata['items'] if '/android_control-' in x['name']],key=lambda x:x['name'])[:args.shards]
    objects=[x for x in metadata['items'] if x['name'].endswith(('/splits.json','/test_subsplits.json'))]+objects
    outstanding=0
    for item in objects:
        final=destination/pathlib.Path(item['name']).name
        part=destination/(final.name+'.part')
        have=final.stat().st_size if final.exists() else (part.stat().st_size if part.exists() else 0)
        if part.exists() and pathlib.Path(str(part)+'.aria2').exists():have=min(have,part.stat().st_blocks*512)
        outstanding+=max(0,int(item['size'])-have)
    if shutil.disk_usage(destination).free<outstanding+10*1024**3:raise RuntimeError('Insufficient cache disk space with 10 GiB reserve')
    def fetch(item):
        name=pathlib.Path(item['name']).name;final=destination/name;part=destination/(name+'.part');receipt=destination/(name+'.verified.json')
        part_meta=destination/(name+'.part.metadata.json')
        if part.exists() and part_meta.exists() and json.loads(part_meta.read_text()).get('generation')!=item['generation']:
            old=destination/(name+'.old-generation-'+str(time.time_ns()))
            part.rename(old)
            control=pathlib.Path(str(part)+'.aria2')
            if control.exists():control.rename(pathlib.Path(str(old)+'.aria2'))
        part_meta.write_text(json.dumps(item,indent=2)+'\n')
        if final.is_file() and final.stat().st_size==int(item['size']) and receipt.exists():
            prior=json.loads(receipt.read_text())
            if prior.get('generation')==item['generation'] and prior.get('md5Hash')==item.get('md5Hash'):return name,'cached'
        for attempt in range(5):
            try:
                offset=part.stat().st_size if part.exists() else 0
                if offset>int(item['size']):raise RuntimeError('Partial shard is larger than official object')
                source='https://storage.googleapis.com/gresearch/'+urllib.parse.quote(item['name'])+'?generation='+item['generation']
                control=destination/(name+'.part.aria2')
                if engine=='aria2' and (offset<int(item['size']) or control.exists()):
                    subprocess.run(['aria2c','--continue=true','--split=4','--max-connection-per-server=4','--min-split-size=64M',
                        '--file-allocation=none','--auto-file-renaming=false','--allow-overwrite=false','--summary-interval=0',
                        '--console-log-level=warn','--show-console-readout=false','--download-result=hide','--timeout=90','--connect-timeout=30','--max-tries=3',
                        '--retry-wait=2',f'--stop-with-process={os.getpid()}','--dir',str(destination),'--out',part.name,source],check=True)
                elif engine=='urllib' and control.exists():
                    raise RuntimeError('Segmented resume requires aria2; preserve the .aria2 control file and use --engine aria2')
                elif offset<int(item['size']):
                    request=urllib.request.Request(source,headers={'Range':f'bytes={offset}-'} if offset else {})
                    with urllib.request.urlopen(request,timeout=90) as response:
                        if offset and response.status!=206:offset=0
                        with part.open('ab' if offset else 'wb') as output:
                            while True:
                                block=response.read(4*1024*1024)
                                if not block:break
                                output.write(block)
                if part.stat().st_size!=int(item['size']):raise RuntimeError('Incomplete object')
                digest=hashlib.md5()
                with part.open('rb') as stream:
                    while block:=stream.read(4*1024*1024):digest.update(block)
                if item.get('md5Hash')!=base64.b64encode(digest.digest()).decode():
                    part.unlink();raise RuntimeError('MD5 mismatch; redownloading corrupt partial file')
                part.replace(final);receipt.write_text(json.dumps(item,indent=2)+'\n')
                return name,'verified'
            except Exception:
                if attempt==4:raise
                time.sleep(min(2**attempt,8))
    print(f'Downloading {args.shards}/20 official shards into {destination} ({engine})',flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(fetch,item) for item in objects]
        for task in concurrent.futures.as_completed(futures):print(*task.result(),flush=True)
    report={'status':'verified','shards':args.shards,'bytes':sum(int(x['size']) for x in objects),'directory':str(destination),'engine':engine}
    (destination/'download-status.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report),flush=True)

if __name__=='__main__':main()
