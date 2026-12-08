#!/usr/bin/env python3
"""Fetch the exact released reference data and evaluator, keeping upstream files intact."""
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import hashlib,json,pathlib,tarfile,time,urllib.request,shutil
ROOT=pathlib.Path(__file__).resolve().parents[1]
BASE=pathlib.Path('/var/tmp/causalityflinger-benchmarks-1024/androidcontrol-reference')
REV='a4fca17809a4395ba1fe08d481bb82c790ea7236'
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while b:=f.read(8*1024*1024):h.update(b)
    return h.hexdigest()
def main():
    BASE.mkdir(exist_ok=True);vendor=ROOT/'benchmarks/vendor/infigui_r1';vendor.mkdir(exist_ok=True)
    sources={}
    for name in ('README.md','android_control.py','evaluate_android_control.py'):
        url=f'https://raw.githubusercontent.com/InfiXAI/InfiGUI-R1/{REV}/eval/android_control/{name}'
        path=vendor/name
        if not path.exists():path.write_bytes(urllib.request.urlopen(url,timeout=60).read())
        sources[name]={'url':url,'sha256':sha(path)}
    (vendor/'provenance.json').write_text(json.dumps({'revision':REV,'files':sources},indent=2)+'\n')
    file=BASE/'android_control_test.tar.gz';part=file.with_suffix('.part');size=6429419293;digest='731037cf4f7e9a9f75ddf8cb58b4041e24118b785aaa4651d6d479d066d0f061'
    url='https://huggingface.co/datasets/Reallm-Labs/android_control_test/resolve/92bf0d54e371474bff2a94dd93f087ec6940b54d/android_control_test.tar.gz'
    if not file.exists():
        for attempt in range(8):
            offset=part.stat().st_size if part.exists() else 0
            if offset==size:break
            try:
                req=urllib.request.Request(url,headers={'Range':f'bytes={offset}-'} if offset else {})
                with urllib.request.urlopen(req,timeout=90) as response:
                    if offset and response.status!=206:raise RuntimeError('Server did not honor resume')
                    with part.open('ab' if offset else 'wb') as stream:
                        shutil.copyfileobj(response,stream,8*1024*1024)
            except Exception as e:print('DOWNLOAD_RETRY',attempt,str(e),flush=True);time.sleep(2)
        if part.stat().st_size!=size or sha(part)!=digest:raise RuntimeError('Reference archive size/SHA mismatch')
        part.replace(file)
    if sha(file)!=digest:raise RuntimeError('Reference archive changed')
    print('REFERENCE_ARCHIVE_VERIFIED',file,flush=True)
    dest=BASE/'data';dest.mkdir(exist_ok=True)
    if not (BASE/'ready.json').exists():
        with tarfile.open(file,'r:gz') as archive:
            for member in archive:
                target=dest/member.name
                if member.issym() or member.islnk() or not target.resolve().is_relative_to(dest.resolve()):raise RuntimeError('Unsafe archive entry')
                if member.isdir():target.mkdir(parents=True,exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with archive.extractfile(member) as first,target.open('wb') as second:shutil.copyfileobj(first,second)
        (BASE/'ready.json').write_text(json.dumps({'archive_sha256':digest,'dataset_revision':'92bf0d54e371474bff2a94dd93f087ec6940b54d','evaluator_revision':REV,'sources':sources},indent=2)+'\n')
    print('REFERENCE_DATA_READY',str(dest),flush=True)
if __name__=='__main__':main()
