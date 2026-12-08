"""Official AndroidWorld tasks for the isolated thinking-on experiment."""

import copy
import fcntl
import hashlib
import os
import pickle
import subprocess
import time
from unittest.mock import patch

from control_a11y_data import BASELINE, ROOT, read, save
from gpu_policy import apply_gpu_policy

apply_gpu_policy()


def same_observation_save(actuation, json_action, original):
    def click(text, controller, case_sensitive=False):
        if text != 'SAVE':
            return original(text, controller, case_sensitive)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            elements = controller.get_ui_elements()
            index, distance = actuation._find_target_element(elements, text, case_sensitive)
            if distance <= 1 and 0 <= index < len(elements) and elements[index].bbox_pixels:
                action = json_action.JSONAction(action_type='click', index=index)
                actuation.execute_adb_action(action, elements, (0, 0), controller)
                return
            time.sleep(.1)
        raise ValueError('Contact editor did not expose its SAVE button')
    return click


def reconnect_network(ensure_reference_network):
    for attempt in range(3):
        try:
            ensure_reference_network()
            return
        except (subprocess.SubprocessError, RuntimeError):
            if attempt == 2:
                raise
            time.sleep(2)


def run(model, slot, store, *, selected_tasks=None, common=None, answer_terminal=False, require_image=True):
    from absl import flags, logging
    from android_world import checkpointer, registry, suite_utils
    from android_world.agents import base_agent
    from android_world.env import actuation, env_launcher, json_action
    from androidworld_runtime import app_catalog
    from recover_world_transport import ensure_reference_network
    from retry_osmand_marker import ensure_marker_db
    from run_world_full import NativeActor
    from run_world_reference import aggregate, claim, clean

    if os.environ.get('CAUSALITY_WORLD_SLOT') != str(slot):
        raise RuntimeError('Incorrect emulator slot')
    if not flags.FLAGS.is_parsed():
        flags.FLAGS(['world_thinking_worker'])
    logging.set_verbosity(logging.WARNING)
    common = common or BASELINE / 'common'
    payload = (common / 'androidworld-params.pkl').read_bytes()
    if hashlib.sha256(payload).hexdigest() != read(common / 'androidworld-selection.json')['native_params_sha256']:
        raise RuntimeError('Official parameters changed')
    params = pickle.loads(payload)
    family = registry.TaskRegistry.ANDROID_WORLD_FAMILY
    tasks = registry.TaskRegistry().get_registry(family)
    if len(params) != 116 or set(params) != set(tasks):
        raise RuntimeError('Refusing partial official suite')
    if selected_tasks is not None and (not selected_tasks or not set(selected_tasks) <= set(tasks)):
        raise ValueError('Unknown or empty AndroidWorld repair selection')
    out = store / model / 'androidworld'
    out.mkdir(parents=True, exist_ok=True)
    state = out / 'workers' / f'{slot}.json'

    def progress(stage, task=None):
        save(state, {'slot': slot, 'stage': stage, 'task': task, 'model': model,
                     'pid': os.getpid(), 'updated_epoch': time.time()})

    with (ROOT / f'benchmarks/runtime/full-world-slot-{slot}.lock').open('a') as lock:
        for _ in range(180):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(2)
        else:
            raise RuntimeError(f'Emulator slot {slot} did not become available')
        progress('starting')
        adb = '/opt/android-sdk/platform-tools/adb'
        for _ in range(150):
            try:
                boot = subprocess.run([adb, '-s', 'emulator-5554', 'shell', 'getprop', 'sys.boot_completed'],
                                      capture_output=True, text=True, timeout=8)
                if boot.returncode == 0 and boot.stdout.strip() == '1':
                    break
            except subprocess.TimeoutExpired:
                pass
            time.sleep(2)
        else:
            raise RuntimeError(f'Emulator slot {slot} did not boot')
        reconnect_network(ensure_reference_network)
        env = env_launcher.load_and_setup_env(adb_path=adb, emulator_setup=False)
        try:
            apps = app_catalog(env)
            for name, values in params.items():
                if selected_tasks is not None and name not in selected_tasks:
                    continue
                with claim(out, name) as owned:
                    if not owned:
                        continue
                    task_root = out / name
                    progress('running', name)
                    attempt = out / 'attempts' / f'{name}-{time.time_ns()}'
                    attempt.mkdir(parents=True)
                    folder = attempt / 'episode'
                    reconnect_network(ensure_reference_network)
                    task = tasks[name](copy.deepcopy(values))
                    task.set_device_time(env)

                    if name == 'OsmAndMarker':
                        ensure_marker_db()
                        restore = task._initialize_apps

                        def initialize_marker_apps(environment):
                            restore(environment)
                            ensure_marker_db()

                        task._initialize_apps = initialize_marker_apps
                    actor = NativeActor(env, model, folder, apps, answer_terminal=answer_terminal, require_image=require_image,
                                        shared_policy=os.environ.get('CAUSALITY_SHARED_AGENT_CORE') == '1')
                    thinking = 0

                    class Agent(base_agent.EnvironmentInteractingAgent):
                        def reset(self, go_home=False):
                            actor.reset(go_home)

                        def step(self, goal):
                            nonlocal thinking
                            done, row = actor.step(goal, max_steps=self._max_steps)
                            reply = row.get('reply', {})
                            if 'raw_response' in reply and (not require_image or reply.get('image_input', {}).get('count') == 1):
                                thinking += bool(reply.get('thinking', {}).get('observed_chars'))
                            return base_agent.AgentInteractionResult(done=done, data={'control_status': row['control_status']})

                    suite = suite_utils.Suite({name: [task]})
                    suite.suite_family = family
                    cp = checkpointer.IncrementalCheckpointer(str(attempt / 'checkpoint'))
                    if name == 'SimpleSmsResend':
                        original = actuation.find_and_click_element
                        stable = same_observation_save(actuation, json_action, original)
                        initialize = task.initialize_task

                        def initialize_contact(environment):
                            with patch.object(actuation, 'find_and_click_element', stable):
                                initialize(environment)

                        task.initialize_task = initialize_contact
                    rows = suite_utils.run(suite, Agent(env, model, transition_pause=None), checkpointer=cp,
                                           process_episodes_fn=lambda *args, **kwargs: None)
                    calls = actor.model_calls
                    if len(rows) != 1 or rows[0].get('exception_info') or rows[0].get('is_successful') is None or not calls:
                        save(attempt / 'unscored.json', {'model_calls': calls, 'metadata': clean(rows)})
                        print('THINKING_WORLD_NEEDS_RETRY', model, name, calls, flush=True)
                        continue
                    result = {**clean(rows[0]), 'emulator_slot': slot}
                    save(folder / 'official-metadata.json', result)
                    save(folder / 'result.json', {'task': name, 'status': 'completed',
                                                 'official_agent_success': result['is_successful'],
                                                 'steps': result['episode_length'], 'emulator_slot': slot,
                                                 'model_calls_with_image': calls if require_image else 0,
                                                 'model_calls': calls, 'thinking_observations': thinking,
                                                 'official_metadata_file': 'official-metadata.json'})
                    checkpoints = out / 'official-checkpoints'
                    checkpoints.mkdir(exist_ok=True)
                    saved_checkpoint = checkpoints / name
                    if saved_checkpoint.exists():
                        saved_checkpoint.rename(attempt / 'interrupted-checkpoint')
                    (attempt / 'checkpoint').rename(saved_checkpoint)
                    folder.rename(task_root)
                    aggregate(out, list(params))
                    print('THINKING_WORLD_SCORED', model, name, result['is_successful'], calls, thinking, flush=True)
            progress('completed')
            aggregate(out, list(params))
        finally:
            env.close()
