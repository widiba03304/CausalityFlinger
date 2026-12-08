#!/usr/bin/env python3
"""Run only the dedicated AndroidWorld wrapper and preserve the actual process exit code."""
try:
    from gpu_policy import apply_gpu_policy
except ModuleNotFoundError:
    from scripts.gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,json,pathlib,subprocess,sys,time

ROOT=pathlib.Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=pathlib.Path,required=True);args=parser.parse_args()
    out=args.output;out.mkdir(parents=True,exist_ok=True)
    completed=out/'androidworld/summary.json'
    if completed.exists() and json.loads(completed.read_text()).get('status')=='completed':
        print('Completed run already exists; preserving its logs and exit record.');return
    began=time.monotonic()
    with (out/'androidworld-run.log').open('w') as log:
        result=subprocess.run([sys.executable,str(ROOT/'scripts/gui-benchmarks.py'),'exec','--','python','-u',
            'benchmarks/run_androidworld_v3.py','--output',str(out)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
    (out/'execution-status.json').write_text(json.dumps({'runner_wrapper_exit_code':result.returncode,'wall_seconds':round(time.monotonic()-began,2)},indent=2)+'\n')
    raise SystemExit(result.returncode)

if __name__=='__main__':main()
