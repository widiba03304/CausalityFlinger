"""Isolated thinking-on adapter for the pinned benchmark models."""

import argparse
import dataclasses
import functools
import hashlib
import json
import os
import pathlib
import signal
import socketserver
import subprocess
import sys
import threading
import time
from urllib.error import HTTPError

from control_a11y_data import BASELINE, CONFIG, ROOT, save
from gpu_policy import ALLOWED, apply_gpu_policy, require_gpu_container

GPU_POLICY = apply_gpu_policy()

import matrix_policy
import reference_control_policy
from matrix_images import decode_screenshot, gemma_content, qwen_content
from run_control_a11y import augmented_compiler
from serve_matrix import http

STORE = BASELINE.parent / 'thinking-on-20261206'
SOCKETS = BASELINE.parent / 'cf-th26'
THINKING = 256
ACTION_TOKENS = CONFIG['generation']['output_tokens']
HOST_CUDA_GPUS = frozenset(range(8))


@functools.lru_cache(maxsize=32)
def reference_template(width, height):
    return reference_control_policy.compile_request(
        {'observation': {'width': width, 'height': height}, 'goal': ''})


def compile_reference(request, tokenizer=None, text_budget=6500):
    observation = request['observation']
    compiled = {**reference_template(observation['width'], observation['height']), 'user': request['goal']}
    if tokenizer and len(tokenizer(compiled['system'] + '\n' + compiled['user'])) > text_budget:
        raise ValueError('Full reference prompt exceeds context reserve; no history truncation is allowed')
    return compiled


A11Y_COMPILE = augmented_compiler(compile_reference)


def model_socket(model, lane=0):
    return SOCKETS / f'{model}-{lane}.sock'


def bound_cuda_uuid(gpu, host_cuda_fanout=False):
    selected = set(map(int, GPU_POLICY['physical_devices'].split(',')))
    allowed = HOST_CUDA_GPUS if host_cuda_fanout else selected & ALLOWED
    if gpu not in allowed or pathlib.Path('/.dockerenv').exists():
        raise ValueError('Host CUDA inference requires an authorized physical GPU')
    line = subprocess.check_output(['nvidia-smi', '-i', str(gpu), '--query-gpu=index,uuid',
                                    '--format=csv,noheader'], text=True).strip()
    index, uuid = (part.strip() for part in line.split(','))
    if index != str(gpu) or not uuid.startswith('GPU-'):
        raise RuntimeError('Host GPU binding did not validate')
    return uuid


def serve(model, gpu, lane, port, uuid, host_cuda_fanout=False, context_history=False,
          single_screen_baseline=False):
    model_id = model['id']
    gemma = model['backend'] == 'litert-vulkan'
    text_only = model.get('text_only', False)
    config = model.get('generation', CONFIG['generation'])
    socket_path = model_socket(model_id, lane)
    store = STORE
    max_images = 1
    max_request = 8 * 1024 * 1024
    thinking_enabled = not context_history and not text_only
    thinking_tokens = THINKING if thinking_enabled else 0
    output_tokens = ACTION_TOKENS + thinking_tokens
    a11y_compile = A11Y_COMPILE
    reference_compile = compile_reference
    if single_screen_baseline and not context_history:
        raise ValueError('Single-screen comparison requires the context benchmark transport')
    use_screen_labels = context_history and not single_screen_baseline
    if context_history:
        import context_history as history

        socket_path = history.SOCKETS / socket_path.name
        store = history.OUT
        max_request = history.MAX_REQUEST
        if use_screen_labels:
            max_images = max(history.CAPS)
            reference_compile = functools.partial(compile_reference, text_budget=history.TEXT_BUDGET)
            a11y_compile = augmented_compiler(reference_compile, text_budget=history.TEXT_BUDGET)
    path = pathlib.Path(model.get('existing_path', BASELINE.parent / 'model-cache' / model['filename']))
    receipt = BASELINE.parent / 'model-cache' / f'{model_id}.verified.json'
    if path.stat().st_size != model['bytes'] or json.loads(receipt.read_text())['sha256'] != model['sha256']:
        raise RuntimeError('Model checkpoint differs from the baseline')
    engine = None
    if gemma:
        if host_cuda_fanout:
            raise ValueError('Expanded host CUDA selection does not apply to Vulkan')
        state = require_gpu_container()
        if gpu not in (6, 7) or state['physical_devices'] != str(gpu):
            raise RuntimeError('Gemma requires its assigned single-GPU container')
        import litert_lm as lm
        cache = store / 'runtime' / (f'litert-{lane}' if gpu == 7 else f'litert-{lane}-gpu{gpu}')
        cache.mkdir(parents=True, exist_ok=True)
        vision = lm.Backend.GPU() if model.get('vision_encoder_backend') == 'gpu' else lm.Backend.CPU()
        engine = lm.Engine(str(path), backend=lm.Backend.GPU(), vision_backend=vision,
                           max_num_images=max_images, max_num_tokens=config['context_tokens'],
                           enable_speculative_decoding=False, cache_dir=str(cache), enable_benchmark=True)
    else:
        if not port or uuid != bound_cuda_uuid(gpu, host_cuda_fanout):
            raise RuntimeError('Expected a bound host CUDA backend')
        url = f'http://127.0.0.1:{port}'
        state = {'physical_devices': str(gpu), 'cuda_visible_devices': uuid, 'container': False}

    lock = threading.Lock()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    def run(request, reply, pixels, window):
        tokenizer = engine.tokenize if gemma else lambda s: http(
            url + '/tokenize', {'content': s, 'add_special': False})['tokens']
        purpose = request.get('purpose')
        reference = purpose in ('reference_control', 'reference_control_a11y')
        if purpose == 'reference_control_a11y':
            compiled = a11y_compile(request, tokenizer)
        elif purpose == 'reference_control':
            compiled = reference_compile(request, tokenizer)
        else:
            if use_screen_labels:
                # The shared actor compiler targets 3500 text tokens.
                world_tokenizer = tokenizer
                reserve = max(0, 3500 - history.TEXT_BUDGET)
                tokenizer = lambda text: [*world_tokenizer(text), *([None] * reserve)]
            compiled = matrix_policy.compile_request(request, tokenizer)
            if text_only:
                compiled['system'] = compiled['system'].replace('Read the attached screenshot together with UI labels', 'Read UI labels')
        reply['prompt'] = {k: compiled[k] for k in ('system', 'user')}
        reply['omitted_elements'] = compiled['omitted_elements']
        shared_labels = None
        if compiled.get('version'):
            from agent_core import screen_label
            reply['agent_core'] = compiled['version']
            shared_labels = screen_label
        if gemma:
            if text_only:
                contents = lm.Contents()
                contents.append(lm.Content.Text(compiled['user']))
            else:
                contents = gemma_content(lm, compiled['user'], pixels)
            if use_screen_labels:
                contents = lm.Contents()
                for (offset, _, _, _), (label, _, image) in zip(window, history.visual_parts(window)):
                    if shared_labels:
                        label = shared_labels(offset)
                    contents.extend((lm.Content.Text(label), lm.Content.ImageBytes(image)))
                contents.append(lm.Content.Text(compiled['user']))
            elif shared_labels and not text_only:
                contents = lm.Contents.of(lm.Content.Text(shared_labels(0)),lm.Content.ImageBytes(pixels),lm.Content.Text(compiled['user']))
            with engine.create_conversation(
                    system_message=compiled['system'],
                    sampler_config=lm.SamplerConfig(top_k=1, top_p=1., temperature=0., seed=0),
                    thinking_config=lm.ThinkingConfig(thinking_enabled, thinking_tokens),
                    max_output_tokens=output_tokens, enable_speculative_decoding=False,
                    constrained_decoding_config=lm.ConstrainedDecodingConfig(
                        enable=True, provider=lm.LiteRtLmConstraintProviderType.LL_GUIDANCE)) as conversation:
                message = conversation.send_message(
                    contents,
                    response_format=lm.ResponseFormat.json(compiled['schema']))
                raw = str(message)
                thought = '\n'.join(message.channels.values())
                reply['runtime_measurements'] = dataclasses.asdict(conversation.get_benchmark_info())
        else:
            contents = compiled['user'] if text_only else qwen_content(compiled['user'], request['image'])
            if use_screen_labels:
                contents = []
                for (offset, _, _, _), (label, attachment, _) in zip(window, history.visual_parts(window)):
                    if shared_labels:
                        label = shared_labels(offset)
                    contents.append({'type': 'text', 'text': label})
                    contents.append(qwen_content('', attachment)[0])
                contents.append({'type': 'text', 'text': compiled['user']})
            elif shared_labels and not text_only:
                contents.insert(0,{'type':'text','text':shared_labels(0)})
            payload = {
                'model': model_id,
                'messages': [{'role': 'system', 'content': compiled['system']},
                             {'role': 'user', 'content': contents}],
                'temperature': 0, 'top_p': 1., 'top_k': 1, 'seed': 0, 'max_tokens': output_tokens,
                'chat_template_kwargs': {'enable_thinking': thinking_enabled},
                'response_format': {'type': 'json_schema', 'json_schema': {
                    'name': 'android_action', 'strict': True, 'schema': compiled['schema']}},
            }
            if thinking_enabled:
                payload['reasoning_budget_tokens'] = thinking_tokens
            try:
                response = http(url + '/v1/chat/completions', payload)
            except HTTPError as error:
                # llama.cpp reports a generated, unparseable action as HTTP 500.
                # Only this confirmed output error belongs in the scoring denominator.
                detail = error.read(8192).decode('utf-8', 'replace')
                if error.code != 500 or 'The model produced output that does not match the expected peg-native format' not in detail:
                    raise
                reply.update(raw_response='', thinking={'enabled': thinking_enabled, 'budget': thinking_tokens,
                                                       'observed_chars': 0, 'sha256': None},
                             status='error', error_type='ModelOutputFormatError',
                             error='llama.cpp rejected the generated action format')
                return
            if response.get('model') not in (None, model_id):
                raise RuntimeError('CUDA server returned the wrong model')
            choice = response['choices'][0]
            raw = choice['message'].get('content') or ''
            thought = choice['message'].get('reasoning_content') or ''
            reply['usage'] = response.get('usage')
            reply['finish_reason'] = choice.get('finish_reason')
        reply['raw_response'] = raw
        reply['thinking'] = {'enabled': thinking_enabled, 'budget': thinking_tokens, 'observed_chars': len(thought.strip()),
                             'sha256': hashlib.sha256(thought.encode()).hexdigest() if thought.strip() else None}
        reply['action'] = (reference_control_policy.parse(raw) if reference else
                           matrix_policy.parse(raw, compiled, request['observation']))
        reply['status'] = 'ok'

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            reply = {'model_id': model_id, 'model_sha256': model['sha256'], 'quantization': model['quantization'],
                     'gpu_policy': state, 'model_load_count': 1, 'extra_completion_model_calls': 0}
            started = time.monotonic()
            try:
                request = json.loads(self.rfile.readline(max_request))
                reply['id'] = request['id']
                if request['model_id'] != model_id:
                    raise RuntimeError('Incorrect model requested')
                pixels, window = None, None
                if not text_only:
                    pixels, info = decode_screenshot(request.get('image'), request['observation'])
                    reply['image_input'] = {**info, 'count': 1}
                    if context_history:
                        window = history.decode_window(request, (pixels, info))
                if window is not None:
                    if len(window) > max_images:
                        raise ValueError('Too many screenshots for this evaluation condition')
                    reply['image_input'].update(screen_count=len(window), screens=[
                        {'steps_ago': offset, **metadata} for offset, _, _, metadata in window])
                if engine:
                    with lock:
                        run(request, reply, pixels, window)
                else:
                    run(request, reply, pixels, window)
            except Exception as error:
                reply.update(status='error', error_type=type(error).__name__, error=str(error))
            reply['wall_ms'] = round((time.monotonic() - started) * 1000, 2)
            try:
                self.wfile.write(json.dumps(reply, ensure_ascii=False).encode() + b'\n')
            except BrokenPipeError:
                pass

    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    try:
        with Server(str(socket_path), Handler) as server:
            os.chmod(socket_path, 0o600)
            save(store / model_id / 'inference' / f'lane-{lane}.json', {
                'pid': os.getpid(), 'physical_gpu': gpu, 'runtime_ordinal': 0, 'policy': state,
                'thinking_enabled': thinking_enabled, 'reasoning_tokens': thinking_tokens,
                'max_output_tokens': output_tokens, 'port': port,
            })
            server.timeout = 1
            while not stop.is_set():
                server.handle_request()
    finally:
        socket_path.unlink(missing_ok=True)
        if engine:
            engine.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', required=True, choices=[m['id'] for m in CONFIG['models']])
    parser.add_argument('--gpu', required=True, type=int, choices=sorted(HOST_CUDA_GPUS))
    parser.add_argument('--authorize-benchmark-host-cuda', action='store_true')
    parser.add_argument('--context-history', action='store_true')
    parser.add_argument('--lane', type=int, default=0, choices=range(7))
    parser.add_argument('--port', type=int)
    parser.add_argument('--uuid', default='')
    args = parser.parse_args()
    selected = next(m for m in CONFIG['models'] if m['id'] == args.model)
    serve(selected, args.gpu, args.lane, args.port, args.uuid, args.authorize_benchmark_host_cuda,
          args.context_history)
