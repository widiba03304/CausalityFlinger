"""Call the unmodified, pinned paper-author evaluator; do not approximate boxes."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import importlib.util
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('infigui_reference_evaluator',ROOT/'benchmarks/vendor/infigui_r1/evaluate_android_control.py');UPSTREAM=importlib.util.module_from_spec(spec);spec.loader.exec_module(UPSTREAM)

def score(reply,reference,width,height):
    if reply.get('status')!='ok':return {'type_match':False,'step_success':False,'parse_error':True,'reference_click_counted':False,'correct_click':False}
    try:
        action=reply['action'];type_match,success=UPSTREAM.evaluate_android_control_action(action,reference,width,height,width,height,pred_type='abs_resized',gt_type='abs_resized')
        return {'type_match':bool(type_match),'step_success':bool(success),'parse_error':False,'reference_click_counted':reference['action']=='click','correct_click':bool(success and action['action']=='click')}
    except Exception as e:return {'type_match':False,'step_success':False,'parse_error':True,'reference_click_counted':False,'correct_click':False,'error':str(e)}
