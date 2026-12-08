"""Retry the single AndroidWorld contact-setup failure using the active baseline backend."""

import copy
import datetime
import fcntl
import hashlib
import os
import pathlib
import pickle
import shutil
import time
from unittest.mock import patch

from retry_osmand_marker import BASE, ROOT, digest, read
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

from world_parallel import save

MODEL = 'qwen3.5-4b-q8_0'
TASK = 'SimpleSmsResend'
SLOT = '3'
WORLD = BASE / MODEL / 'androidworld'
AUDIT = BASE / 'sms-resend-recovery'


def check_original():
    previous = read(WORLD / TASK / 'official-metadata.json')
    summary = read(WORLD / 'summary.json')
    error = previous.get('exception_info') or ''
    if (previous['task_template'] != TASK or previous['is_successful'] is not None
            or 'contacts_utils.add_contact' not in error or 'Invalid element index:' not in error
            or summary['valid_official_trials'] != 115 or summary['evaluator_errors'] != 1):
        raise RuntimeError('Refusing to change a result outside the known contact-setup failure')


def retry():
    import matrix_client
    from absl import flags, logging
    from android_world import checkpointer, registry, suite_utils
    from android_world.agents import base_agent
    from android_world.env import actuation, env_launcher, json_action
    from androidworld_runtime import FreshObserver, app_catalog
    from recover_world_transport import ensure_reference_network
    from run_world_full import NativeActor
    from run_world_reference import aggregate, clean

    if os.environ.get('CAUSALITY_WORLD_SLOT') != SLOT:
        raise RuntimeError('Run this repair through the dedicated idle emulator slot')
    frozen = read(BASE / 'frozen-sources.json')
    if any(digest(ROOT / name) != sha for name, sha in frozen.items()):
        raise RuntimeError('Frozen benchmark implementation changed')
    manifest = read(BASE / 'common/androidworld-selection.json')
    payload = (BASE / 'common/androidworld-params.pkl').read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest['native_params_sha256']:
        raise RuntimeError('Official task parameters changed')
    params = pickle.loads(payload)
    receipt = read(BASE / MODEL / 'inference-server.json')
    if receipt['model']['id'] != MODEL or receipt['physical_gpu'] != 6 or receipt['cuda_runtime_ordinal'] != 0:
        raise RuntimeError('Expected the active baseline model on physical GPU 6')
    if not matrix_client.socket_path(MODEL).is_socket():
        raise RuntimeError('The baseline inference socket is not available')

    def record_inventory():
        return {
            str(path.relative_to(WORLD)): digest(path)
            for name in params if name != TASK
            for path in (WORLD / name / 'official-metadata.json', WORLD / name / 'result.json')
        }

    with (ROOT / f'benchmarks/runtime/full-world-slot-{SLOT}.lock').open('a') as device_lock, (
            WORLD / 'task-locks' / f'{TASK}.lock').open('a') as task_lock:
        for lock in (device_lock, task_lock):
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check_original()
        inventory = record_inventory()
        out = AUDIT / datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        out.mkdir(parents=True)
        save(out / 'run.json', {
            'model': MODEL, 'task': TASK, 'emulator_slot': int(SLOT), 'physical_gpu': 6,
            'runtime_ordinal': 0, 'backend_receipt': receipt, 'retry_source_sha256': digest(pathlib.Path(__file__)),
        })
        if not flags.FLAGS.is_parsed():
            flags.FLAGS(['retry_sms_resend'])
        logging.set_verbosity(logging.WARNING)
        ensure_reference_network()
        env = env_launcher.load_and_setup_env(adb_path='/opt/android-sdk/platform-tools/adb', emulator_setup=False)
        try:
            tasks = registry.TaskRegistry().get_registry(registry.TaskRegistry.ANDROID_WORLD_FAMILY)
            if len(params) != 116 or set(params) != set(tasks):
                raise RuntimeError('Unexpected official suite coverage')
            task = tasks[TASK](copy.deepcopy(params[TASK]))
            task.set_device_time(env)
            actor = NativeActor(env, MODEL, out / 'episode', app_catalog(env))
            initialize = task.initialize_task
            find_and_click = actuation.find_and_click_element

            def click_save(element_text, controller, case_sensitive=False):
                if element_text != 'SAVE':
                    return find_and_click(element_text, controller, case_sensitive)
                # The original helper finds an index and then fetches a new
                # list. Search and actuate against one list as the dialog settles.
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    elements = controller.get_ui_elements()
                    index, distance = actuation._find_target_element(elements, element_text, case_sensitive)
                    if distance <= 1 and 0 <= index < len(elements) and elements[index].bbox_pixels:
                        action = json_action.JSONAction(action_type='click', index=index)
                        actuation.execute_adb_action(action, elements, (0, 0), controller)
                        save(out / 'fixture.json', {'action': 'SAVE', 'matched_index': index,
                                                   'elements_in_same_observation': len(elements)})
                        return
                    time.sleep(.1)
                raise ValueError('Contact editor did not expose its SAVE button')

            def initialize_with_stable_save(environment):
                with patch.object(actuation, 'find_and_click_element', click_save):
                    initialize(environment)

            task.initialize_task = initialize_with_stable_save

            class Agent(base_agent.EnvironmentInteractingAgent):
                def step(self, goal):
                    observer = FreshObserver(env)
                    if observer.servicer is not actor.observer.servicer:
                        observer.sequence = actor.observer.sequence
                        observer.last_action_end = actor.observer.last_action_end
                        actor.observer = observer
                    done, row = actor.step(goal)
                    return base_agent.AgentInteractionResult(done=done, data={'control_status': row['control_status']})

            suite = suite_utils.Suite({TASK: [task]})
            suite.suite_family = registry.TaskRegistry.ANDROID_WORLD_FAMILY
            checkpoint = checkpointer.IncrementalCheckpointer(str(out / 'checkpoint'))
            rows = suite_utils.run(suite, Agent(env, MODEL, transition_pause=None), checkpointer=checkpoint,
                                   process_episodes_fn=lambda *args, **kwargs: None)
            replies = [read(p).get('reply', {}) for p in (out / 'episode').glob('[0-9][0-9][0-9].json')]
            calls = sum(r.get('image_input', {}).get('count') == 1 and 'raw_response' in r
                        and r.get('model_sha256') == receipt['model']['sha256'] for r in replies)
            if len(rows) != 1 or rows[0].get('exception_info') or rows[0].get('is_successful') is None or not calls:
                save(out / 'unscored.json', {'metadata': clean(rows), 'model_calls': calls})
                raise RuntimeError(f'Single retry failed to produce a valid score: {out}')
            metadata = {**clean(rows[0]), 'emulator_slot': int(SLOT)}
            save(out / 'episode/official-metadata.json', metadata)
            save(out / 'episode/result.json', {
                'task': TASK, 'status': 'completed', 'official_agent_success': metadata['is_successful'],
                'steps': metadata['episode_length'], 'emulator_slot': int(SLOT),
                'official_metadata_file': 'official-metadata.json',
            })
        finally:
            env.close()

        check_original()
        previous = out / 'original'
        previous.mkdir()
        for name in ('summary.json', 'official-per-task.json'):
            shutil.copyfile(WORLD / name, previous / name)
        replacements = (
            (WORLD / TASK, out / 'episode', previous / 'episode'),
            (WORLD / 'official-checkpoints' / TASK, out / 'checkpoint', previous / 'checkpoint'),
        )
        for original, new, archive in replacements:
            if not original.is_dir() or not new.is_dir() or archive.exists():
                raise RuntimeError('Unexpected result or checkpoint paths before promotion')
        try:
            for original, new, archive in replacements:
                original.rename(archive)
                new.rename(original)
            aggregate(WORLD, list(params))
            summary = read(WORLD / 'summary.json')
            if summary['valid_official_trials'] != 116 or summary['evaluator_errors'] or record_inventory() != inventory:
                raise RuntimeError('Retry coverage or preservation check failed')
        except Exception:
            for original, new, archive in reversed(replacements):
                if archive.exists():
                    if original.exists():
                        original.rename(new)
                    archive.rename(original)
            for name in ('summary.json', 'official-per-task.json'):
                save(WORLD / name, read(previous / name))
            raise
        result = {
            'model': MODEL, 'task': TASK, 'official_agent_success': metadata['is_successful'],
            'steps': metadata['episode_length'], 'model_calls_with_image': calls,
            'world_valid': summary['valid_official_trials'], 'world_errors': summary['evaluator_errors'],
            'world_success_sum': summary['official_success_sum'], 'world_success_rate': summary['official_success_rate'],
            'unchanged_other_result_files': len(inventory), 'archive': str(previous),
        }
        save(out / 'outcome.json', result)
        print('RETRY_SCORED', result, flush=True)


if __name__ == '__main__':
    retry()
