"""Past-screen attachments and dialogue history for the queued context experiment."""

import json
import pathlib
import socket
import uuid

from control_a11y_data import BASELINE, CONFIG, key, read
from gpu_policy import apply_gpu_policy

apply_gpu_policy()

import matrix_client
import matrix_images

CAPS = (4,)
BASE_RUN = BASELINE.parent / 'thinking-on-20261206'
OUT = BASELINE.parent / 'context-history-off-20261206'
SOCKETS = BASELINE.parent / 'cf-hf26'
MAX_REQUEST = 48 * 1024 * 1024
TEXT_BUDGET = (CONFIG['generation']['context_tokens']
               - max(CAPS) * CONFIG['vision']['qwen_max_image_tokens']
               - CONFIG['generation']['output_tokens'] - 256)


def condition(cap):
    if cap not in CAPS:
        raise ValueError(f'Unsupported screen window: {cap}')
    return OUT / f'frames-{cap}'


def paired_control(row, baseline_dir):
    episode, step = key(row)
    baseline = read(baseline_dir / str(episode) / f'{step:03d}.json')
    current, previous = row['reply'], baseline['reply']
    current_image = current['image_input']['sha256']
    if (key(baseline) != (episode, step) or current['model_sha256'] != previous['model_sha256']
            or not current_image or current_image != previous['image_input']['sha256']):
        raise RuntimeError(f'AndroidControl baseline input mismatch at {(episode, step)}')
    before, after = baseline['score']['step_success'], row['score']['step_success']
    return {'paired_steps': 1, 'baseline_success': int(before), 'context_success': int(after),
            'gained': int(after and not before), 'lost': int(before and not after),
            'text_prompt_changed': int(current['prompt'] != previous['prompt'])}


def control_windows(features):
    by_step = {key(feature): feature for feature, _ in features}
    if len(by_step) != len(features):
        raise ValueError('Duplicate AndroidControl feature identities')
    windows = {}
    for episode, step in by_step:
        prior = []
        for prev in range(max(0, step - max(CAPS) + 1), step):
            frame = by_step[episode, prev]
            prior.append((step - prev, frame['screenshot'], frame))
        windows[episode, step] = prior
    return windows


def world_context(screenshot, cap):
    screenshot = pathlib.Path(screenshot)
    current = int(screenshot.stem)
    turns, prior = [], []
    for step in range(max(0, current - 8), current):
        path = screenshot.with_name(f'{step:03d}.json')
        row = read(path)
        turn = {'turn': step + 1, 'result': row['control_status']}
        action = row.get('model_action')
        if action:
            turn['assistant_action'] = {k: v for k, v in action.items() if not k.startswith('_')}
        if row.get('executed_action') and row['executed_action'] != turn.get('assistant_action'):
            turn['executed_action'] = row['executed_action']
        if row.get('error'):
            turn['feedback'] = row['error'][:200]
        turns.append(turn)
        if row.get('reply', {}).get('image_input', {}).get('count') == 1:
            prior.append((current - step, path.with_suffix('.png'), row['observation']))
    return turns, prior[-(cap - 1):] if cap > 1 else []


def infer(model, observation, goal, socket_path, screenshot, prior=(), history=(), apps=(),
          feedback=None, purpose='act'):
    def encode(path, metadata):
        return matrix_images.encode_screenshot(path, metadata, CONFIG['vision']['max_long_edge'],
                                               shared=bool((feedback or {}).get('agent_core')))

    if history and feedback and 'previous_visible_content_changed' in feedback:
        history = [*history[:-1], {**history[-1], 'visible_content_changed': feedback['previous_visible_content_changed']}]
    request = {'id': uuid.uuid4().hex, 'model_id': model, 'observation': observation,
               'goal': goal, 'history': list(history), 'apps': list(apps),
               'feedback': feedback or {}, 'purpose': purpose,
               'image': encode(screenshot, observation),
               'prior_images': [{'steps_ago': offset, 'image': encode(path, metadata)}
                                for offset, path, metadata in prior]}
    payload = json.dumps(request, ensure_ascii=False).encode() + b'\n'
    if len(payload) > MAX_REQUEST:
        raise ValueError('Screen window exceeds the inference transport size limit')
    try:
        with socket.socket(socket.AF_UNIX) as stream:
            stream.settimeout(600)
            stream.connect(str(socket_path))
            stream.sendall(payload)
            with stream.makefile('rb') as reply_stream:
                reply = json.loads(reply_stream.readline(16 * 1024 * 1024))
        if reply.get('id') != request['id'] or reply.get('model_id') != model:
            raise ValueError('Inference identity mismatch')
    except (OSError, ValueError) as error:
        raise matrix_client.BackendUnavailable(str(error)) from error
    if 'raw_response' not in reply or reply.get('image_input', {}).get('screen_count') != len(prior) + 1:
        raise matrix_client.BackendUnavailable(str(reply.get('error', 'Incomplete visual inference')))
    return reply


def decode_window(request, current):
    prior = request['prior_images']
    if not isinstance(prior, list) or len(prior) >= max(CAPS):
        raise ValueError('Invalid screen window length')
    window = []
    for frame in prior:
        offset, attachment = frame['steps_ago'], frame['image']
        if type(offset) is not int or offset <= 0 or (window and offset >= window[-1][0]):
            raise ValueError('Earlier screenshots must be in chronological order')
        geometry = {'width': attachment['original_width'], 'height': attachment['original_height']}
        pixels, info = matrix_images.decode_screenshot(attachment, geometry)
        window.append((offset, attachment, pixels, info))
    pixels, info = current
    window.append((0, request['image'], pixels, info))
    return window


def visual_parts(window):
    for offset, attachment, pixels, _ in window:
        label = (f'Earlier screen, {offset} decision step(s) ago. For context.' if offset else
                 'Current screen. Base the next action and coordinates on this screen.')
        yield label, attachment, pixels
