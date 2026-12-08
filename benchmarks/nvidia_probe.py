"""Verify the exact pinned bundle on the allowed NVIDIA GPU; no CPU fallback."""

import sys as _gpu_sys, pathlib as _gpu_path
_gpu_sys.path.insert(0,str(_gpu_path.Path(__file__).resolve().parents[1]/"scripts"))
from gpu_policy import apply_gpu_policy, require_gpu_container
require_gpu_container()
import dataclasses,json,pathlib,time
import litert_lm as lm

ROOT=pathlib.Path(__file__).resolve().parents[1]
lm.set_min_log_severity(lm.LogSeverity.INFO)
t=time.monotonic()
with lm.Engine(str(ROOT/'downloads/models/gemma-4-E2B-it.litertlm'),backend=lm.Backend.GPU(),max_num_tokens=2048,
    cache_dir=str(ROOT/'benchmarks/runtime/litert-nvidia-cache'),enable_benchmark=True,enable_speculative_decoding=False) as engine:
    print('GPU_ENGINE_READY',time.monotonic()-t,flush=True)
    with engine.create_conversation(messages=[lm.Message.system('Return one JSON array only: ["DONE"].')],
        sampler_config=lm.SamplerConfig(top_k=1,top_p=1.,temperature=0.,seed=0),thinking_config=lm.ThinkingConfig(False,0),max_output_tokens=48,
        enable_speculative_decoding=False) as c:
        print(c.send_message('The task is already complete. Return the action.'),flush=True)
        print(json.dumps(dataclasses.asdict(c.get_benchmark_info())),flush=True)
