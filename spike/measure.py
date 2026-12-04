"""Isolated phase-0 measurements. Requires local Docker GPU support and Pillow."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ('vllm/vllm-openai:v0.34.0', 'vllm/vllm-openai:v0.33.0')
SEED = 156
CONTEXT = 8192
CONTEXT_PROMPT = (' blue' * 8060) + '\nChỉ trả lời OK.'
SERVED = 'vifin-spike'
HOST_PORT = 18000
MODELS = {
    'qwen3-vl-2b-awq': ('cyankiwi/Qwen3-VL-2B-Instruct-AWQ-4bit', '185a892e36df22e886683eb9c3f215086a8818ca'),
    'qwen3-vl-4b-awq': ('cyankiwi/Qwen3-VL-4B-Instruct-AWQ-4bit', 'cb916a2964d9fadfc7f623f47525da9c69ea2cd3'),
}
GOLD = {
    'seller': 'TIỆM MẪU 156',
    'seller_address': '12 PHỐ MẪU',
    'issued_at': '2026-12-04T07:30:00',
    'total_vnd': 125000,
}


def run(*args, check=True):
    return subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          timeout=30, cwd=ROOT, check=check)


def gpu_snapshot():
    result = run('nvidia-smi', '--query-gpu=name,memory.total,memory.used,memory.free,driver_version',
                 '--format=csv,noheader,nounits')
    name, total, used, free, driver = (field.strip() for field in result.stdout.splitlines()[0].split(','))
    return {'name': name, 'total_mib': int(total), 'used_mib': int(used), 'free_mib': int(free), 'driver': driver}


def request(endpoint, payload=None, timeout=90):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode('utf-8')
    req = Request(f'http://127.0.0.1:{HOST_PORT}{endpoint}', data=body,
                  headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)


def chat(messages, max_tokens=100, **extra):
    start = time.perf_counter()
    result = request('/v1/chat/completions', {'model': SERVED, 'messages': messages,
                                            'max_tokens': max_tokens, 'temperature': 0,
                                            'seed': SEED, **extra})
    duration_ms = round((time.perf_counter() - start) * 1000, 1)
    return result['choices'][0]['message'], result.get('usage', {}), duration_ms


def ready(container):
    deadline = time.monotonic() + 270
    while time.monotonic() < deadline:
        state = run('docker', 'inspect', '--format', '{{.State.Running}}', container)
        if state.stdout.strip() != 'true':
            raise RuntimeError('Container exited before the API became ready. See server.log.')
        try:
            return request('/v1/models', timeout=2)
        except OSError:
            time.sleep(1)
    raise TimeoutError('Model API did not become ready within 270 seconds.')


def receipt_image():
    image = Image.new('RGB', (600, 400), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 35)
    for i, item in enumerate((GOLD['seller'], 'Địa chỉ: ' + GOLD['seller_address'],
                              'Thời gian: 2026-12-04 07:30:00', 'TỔNG THANH TOÁN: 125.000 đ')):
        draw.text((22, 24 + 75 * i), item, fill='black', font=font)
    output = io.BytesIO()
    image.save(output, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(output.getvalue()).decode('ascii')


def check_receipt():
    schema = {'type': 'object', 'properties': {key: {'type': 'integer' if key == 'total_vnd' else 'string'}
                                                for key in GOLD},
              'required': list(GOLD), 'additionalProperties': False}
    prompt = 'Đọc bốn trường trên hóa đơn. Ngày giờ ISO 8601 không kèm múi giờ. Tổng tiền là số nguyên VND.'
    message, usage, ms = chat([{'role': 'user', 'content': [
        {'type': 'image_url', 'image_url': {'url': receipt_image()}}, {'type': 'text', 'text': prompt},
    ]}], max_tokens=180, response_format={'type': 'json_schema', 'json_schema': {'name': 'receipt', 'schema': schema}})
    actual = json.loads(message.get('content') or '{}')
    matches = {key: actual.get(key) == value for key, value in GOLD.items()}
    return {'pass': all(matches.values()), 'duration_ms': ms, 'usage': usage, 'field_matches': matches,
            'actual': actual, 'expected': GOLD}


def check_tool():
    expected = {'start': '2026-11-01', 'end': '2026-12-01', 'category': 'food'}
    definition = {'type': 'function', 'function': {'name': 'query_transactions',
                  'description': 'Đọc tổng chi tiêu giả. Dùng ngày bắt đầu và ngày kết thúc không bao gồm.',
                  'parameters': {'type': 'object', 'properties': {
                      'start': {'type': 'string'}, 'end': {'type': 'string'},
                      'category': {'type': 'string', 'enum': ['food', 'transport']},
                  }, 'required': list(expected), 'additionalProperties': False}}}
    messages = [{'role': 'system', 'content': 'Dùng công cụ cho mọi truy vấn chi tiêu. food là ăn uống; end là ngày không bao gồm.'},
                {'role': 'user', 'content': 'Tháng 11 năm 2026 tôi tiêu bao nhiêu cho ăn uống?'}]
    message, usage, ms = chat(messages, max_tokens=180, tools=[definition], tool_choice='auto')
    calls = message.get('tool_calls') or []
    actual = calls[0]['function'] if len(calls) == 1 else {}
    args = json.loads(actual.get('arguments', '{}'))
    return {'pass': actual.get('name') == 'query_transactions' and args == expected,
            'duration_ms': ms, 'usage': usage, 'actual_name': actual.get('name'), 'actual_arguments': args,
            'expected_arguments': expected, 'calls_count': len(calls)}


def check_context():
    # Budget confirmation uses the token count returned by the API, not a word count.
    message, usage, ms = chat([{'role': 'user', 'content': CONTEXT_PROMPT}], max_tokens=16)
    tokens = usage.get('prompt_tokens', 0)
    return {'pass': 8000 <= tokens <= CONTEXT - 16 and bool(message.get('content')),
            'duration_ms': ms, 'usage': usage, 'configured_max_context_tokens': CONTEXT}


def check_concurrency(near_8k=False):
    barrier = threading.Barrier(4, timeout=10)

    def worker(index):
        barrier.wait()
        if near_8k:
            prompt, output_budget = f'Request {index}.\n{CONTEXT_PROMPT}', 16
        else:
            prompt, output_budget = f'Ghi một câu ngắn về hóa đơn mẫu số {index}.', 48
        msg, usage, ms = chat([{'role': 'user', 'content': prompt}], max_tokens=output_budget)
        context_ok = not near_8k or 8000 <= usage.get('prompt_tokens', 0) <= CONTEXT - output_budget
        return {'pass': context_ok and bool(msg.get('content')), 'duration_ms': ms, 'usage': usage}

    with ThreadPoolExecutor(max_workers=4) as pool:
        requests = list(pool.map(worker, range(1, 5)))
    return {'pass': all(row['pass'] for row in requests), 'parallel_requests': 4,
            'profile': 'near_8k_text_requests' if near_8k else 'short_text_requests', 'requests': requests}


def try_case(check):
    try:
        return check()
    except HTTPError as error:
        return {'pass': False, 'error': f'HTTP {error.code}',
                'details': error.read(1200).decode('utf-8', errors='replace')}
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        return {'pass': False, 'error': type(error).__name__, 'details': str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=MODELS)
    parser.add_argument('experiment_id')
    parser.add_argument('--image', choices=IMAGES, default=IMAGES[0])
    parser.add_argument('--memory-utilization', type=float, default=0.58)
    parser.add_argument('--profile-image-max-edge', type=int, choices=(640,))
    parser.add_argument('--kv-cache-dtype', choices=('auto', 'fp8_e4m3'), default='auto')
    parser.add_argument('--concurrency-at-8k', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,60}', args.experiment_id):
        parser.error('Provide a new simple experiment ID using letters, digits, dashes or underscores.')
    if not 0.3 <= args.memory_utilization <= 0.9:
        parser.error('Memory utilization must be within [0.3, 0.9].')
    model_path = ROOT / 'models' / args.model
    if not (model_path / 'model.safetensors').is_file():
        parser.error(f'Model not downloaded at {model_path}.')
    result_path = ROOT / 'results' / args.experiment_id
    result_path.mkdir(parents=True, exist_ok=False)
    log_dir = ROOT / '.spike' / args.experiment_id
    log_dir.mkdir(parents=True, exist_ok=True)
    container = f'vifin-{args.experiment_id}'
    image_digest = json.loads(run('docker', 'image', 'inspect', args.image, '--format', '{{json .RepoDigests}}').stdout)[0]
    repo_id, model_revision = MODELS[args.model]
    with (model_path / 'model.safetensors').open('rb') as weights:
        weight_sha256 = hashlib.file_digest(weights, 'sha256').hexdigest()
    mm_limit = {'image': 1, 'video': 0}
    mm_processor = {}
    if args.profile_image_max_edge:
        edge = args.profile_image_max_edge
        mm_limit['image'] = {'count': 1, 'width': edge, 'height': edge}
        mm_processor = {'size': {'shortest_edge': 65536, 'longest_edge': edge * edge}}
    config = {'image': args.image, 'image_digest': image_digest, 'model': repo_id,
              'model_revision': model_revision, 'weight_sha256': weight_sha256,
              'seed': SEED, 'max_model_len': CONTEXT, 'max_num_seqs': 4, 'gpu_memory_utilization': args.memory_utilization,
              'tool_call_parser': 'hermes', 'limit_mm_per_prompt': mm_limit, 'mm_processor_kwargs': mm_processor,
              'kv_cache_dtype': args.kv_cache_dtype, 'concurrency_at_8k': args.concurrency_at_8k,
              'enforce_eager': True, 'prefix_caching': False, 'port': HOST_PORT}
    commit = run('git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', 'HEAD').stdout.strip()
    result = {'experiment_id': args.experiment_id, 'at_utc': datetime.now(timezone.utc).isoformat(),
              'status': 'failed', 'commit': commit,
              'harness_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'config': config,
              'hardware_baseline': gpu_snapshot(), 'checks': {}}
    # JSON is a valid YAML 1.2 subset. Write the exact runtime configuration.
    (result_path / 'config.yaml').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    peak = [result['hardware_baseline']['used_mib']]
    stop = threading.Event()

    def sample():
        while not stop.wait(0.15):
            try:
                peak.append(gpu_snapshot()['used_mib'])
            except (OSError, subprocess.SubprocessError, ValueError):
                continue

    sampler = threading.Thread(target=sample, daemon=True)
    started = False
    sampler.start()
    try:
        run('docker', 'run', '-d', '--pull=never', '--name', container, '--gpus', 'all',
            '-p', f'127.0.0.1:{HOST_PORT}:8000', '--shm-size', '1g',
            '--mount', f'type=bind,src={model_path},dst=/model,readonly',
            '-e', 'HF_HUB_OFFLINE=1', '-e', 'HF_HUB_DISABLE_TELEMETRY=1', '-e', 'VLLM_NO_USAGE_STATS=1',
            image_digest, '/model', '--served-model-name', SERVED,
            '--max-model-len', str(CONTEXT), '--max-num-seqs', '4',
            '--gpu-memory-utilization', str(args.memory_utilization), '--enforce-eager',
            '--limit-mm-per-prompt', json.dumps(mm_limit), '--mm-processor-kwargs', json.dumps(mm_processor),
            '--kv-cache-dtype', args.kv_cache_dtype, '--no-enable-prefix-caching',
            '--enable-auto-tool-choice', '--tool-call-parser', 'hermes', '--seed', str(SEED))
        started = True
        ready(container)
        result['runtime'] = request('/version', timeout=5)
        packages = run('docker', 'exec', container, 'python3', '-c',
                       'import json, importlib.metadata as m; print(json.dumps({k:m.version(k) for k in ("vllm","torch","transformers","compressed-tensors")}))',
                       check=False)
        if packages.returncode == 0:
            result['runtime_packages'] = json.loads(packages.stdout)
        cases = [('receipt', check_receipt), ('tool_call', check_tool),
                 ('context_near_8k', check_context), ('concurrency_4', check_concurrency)]
        if args.concurrency_at_8k:
            cases.append(('concurrency_4_near_8k', lambda: check_concurrency(near_8k=True)))
        for name, check in cases:
            result['checks'][name] = try_case(check)
            print(name, result['checks'][name]['pass'], flush=True)
        result['status'] = 'measured'
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        result['failure'] = str(error)
        if isinstance(error, subprocess.CalledProcessError):
            result['failure_detail'] = (error.stderr or '').strip()[:1000]
    finally:
        stop.set()
        sampler.join(timeout=5)
        result['vram_peak_mib'] = max(peak) if len(peak) > 1 else None
        result['vram_samples'] = len(peak)
        if started:
            logs = run('docker', 'logs', container, check=False)
            log_text = logs.stdout + logs.stderr
            (log_dir / 'server.log').write_text(log_text, encoding='utf-8')
            memory_lines = [line for line in log_text.splitlines() if any(key in line.lower() for key in
                            ('gpu kv cache size', 'kv cache memory', 'maximum concurrency',
                             'out of memory', 'free memory on device'))]
            if memory_lines:
                result['memory_diagnostics'] = [re.sub(r'\x1b\[[0-9;]*m', '', line) for line in memory_lines][-8:]
            run('docker', 'rm', '-f', container, check=False)
        (result_path / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result_path / 'result.json')
    return int(result['status'] != 'measured' or not all(check['pass'] for check in result['checks'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
