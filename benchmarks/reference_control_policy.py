"""Use the released InfiGUI-R1 action contract without evaluator labels in prompts."""
import sys,pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from gpu_policy import apply_gpu_policy
apply_gpu_policy()
import ast,json
ROOT=pathlib.Path(__file__).resolve().parents[1]

def compile_request(request,tokenize=None):
    width=request['observation']['width'];height=request['observation']['height']
    source=ROOT/'benchmarks/vendor/infigui_r1/android_control.py'
    tree=ast.parse(source.read_text());assignment=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='tool_system_prompt' for t in n.targets))
    tools=eval(compile(ast.Expression(assignment.value),str(source),'eval'),{'str':str,'w_bar':width,'h_bar':height})
    params=json.loads(tools.split('<tools>\n',1)[1].split('\n</tools>',1)[0])['function']['parameters']
    # The backend returns tool arguments directly; the binding adds the wrapper
    # expected by the upstream record format, without changing the action.
    system='You are a helpful assistant.'+tools+'\nReturn the mobile_use arguments as one JSON object only. Coordinates refer to the ORIGINAL screen resolution stated above.'
    user=request['goal']
    if tokenize and len(tokenize(system+'\n'+user))>6500:raise ValueError('Full reference prompt exceeds context reserve; no history truncation is allowed')
    return {'system':system,'user':user,'schema':params,'omitted_elements':0}

def parse(raw):
    action=json.loads(raw)
    if not isinstance(action,dict) or action.get('action') not in ('key','click','long_press','swipe','type','system_button','open','wait','terminate'):raise ValueError('Invalid reference action')
    if action['action'] in ('click','long_press','swipe'):
        for key in (('coordinate','coordinate2') if action['action']=='swipe' else ('coordinate',)):
            if not isinstance(action.get(key),list) or len(action[key])!=2 or any(type(x) not in (int,float) for x in action[key]):raise ValueError('Invalid reference coordinates')
    if action['action'] in ('type','open') and not isinstance(action.get('text'),str):raise ValueError('Missing reference text')
    if action['action']=='system_button' and action.get('button') not in ('Back','Home','Menu','Enter'):raise ValueError('Invalid reference button')
    return action

def user_message(episode,step,level):
    progress=''.join(f'Step {n+1}: {json.dumps(action,ensure_ascii=False)}; ' for n,action in enumerate(episode['step_pams'][:step]))
    if level=='low':return 'The user query:  {goal}\nCurrent step query: {step_instruction}\nTask progress (You have done the following operation on the current device): {task_progress}'.format(goal=episode['episode']['goal'],step_instruction=episode['episode']['step_instructions'][step],task_progress=progress)
    return 'The user query:  {goal}\nTask progress (You have done the following operation on the current device): {task_progress}'.format(goal=episode['episode']['goal'],task_progress=progress)
