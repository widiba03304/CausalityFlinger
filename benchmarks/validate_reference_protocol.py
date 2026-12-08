"""Synthetic native multimodal transport check for the reference action contract."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import argparse,json
from PIL import Image
from matrix_client import infer
from reference_control_metrics import score
ROOT=pathlib.Path(__file__).resolve().parents[1]
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model-id',required=True);args=parser.parse_args();config=json.loads((ROOT/'config/gui-benchmark-standard.json').read_text());out=pathlib.Path(config['storage'])/args.model_id/'reference-validation';out.mkdir(exist_ok=True);path=out/'synthetic.png';Image.new('RGB',(1080,2400),'white').save(path)
    reply=infer(args.model_id,{'width':1080,'height':2400,'elements':[]},'The user query:  Wait for the application to finish loading.\nCurrent step query: Wait\nTask progress (You have done the following operation on the current device): ',screenshot=path,purpose='reference_control')
    report={'kind':'synthetic transport/schema only; excluded from benchmark accuracy','reply':reply,'score':score(reply,{'action':'wait'},1080,2400)};(out/'validation.json').write_text(json.dumps(report,indent=2)+'\n')
    if reply.get('status')!='ok' or reply.get('image_input',{}).get('count')!=1:raise RuntimeError('Native reference action transport validation failed')
    print('REFERENCE_ACTION_TRANSPORT_PASSED',args.model_id,flush=True)
if __name__=='__main__':main()
