# Pixel 8 Pro · Gemma 4 LiteRT performance validation

Gemma 4 E2B IT and LiteRT-LM 0.18.1 were kept in place while decision latency on a physical Pixel 8 Pro was reduced.
The default configuration is **OpenCL GPU · compact responses · MTP off · thinking off · generation grammar constraints off**.
Known completion-judgment failures remain, so these results are not an accuracy guarantee for general-purpose automation.

## Changes and causes

Previously, each decision generated `reason/action/element_id` JSON. The current model generates one of
`["CLICK","t1"]`, `["DONE"]`, or `["STOP"]`. A shared parser converts that into a real element_id.
In the final comparison, the median output-token count fell from 28.5 to 7. The reason in the model response is not required by the execution contract.

Shortening the output alone left about 3.4 seconds of `createConversation` latency. With the same compact response,
turning off generation grammar constraints brought this interval to about 12 ms. In the pinned version’s source, a new Conversation
creates an LLGuidance provider and initializes the tokenizer by walking the entire vocabulary.
Read together, the measurements and the source indicate that repeated grammar initialization is the main cause. Model KV copy has not been confirmed as the cause.

- [Conversation source snapshot](../../artifacts/litert-hybrid-research/runtime_conversation_conversation.cc)
- [LLGuidance initialization source snapshot](../../artifacts/litert-hybrid-research/runtime_components_constrained_decoding_llg_constraint_provider.cc)

Because grammar is not enforced at generation time, the model can emit an invalid format.
The response parser checks one array, the command, the type, the length, and aliases in the current observation, and does not execute an invalid response as input.
The Bridge’s session, target, and observation revalidation also remain. The model has no authority to execute input.

## Comparison method and results

Measurements used a physical Pixel 8 Pro, the same pinned model, SDK 0.18.1, greedy decoding, and context 2048.
Each variant judges four screens twice, excluding initialization warmup.
The checks are: selecting Display in Settings, completing when the value is already 2 minutes, selecting 2 minutes from 10 minutes, and completing an already-open Display page.
The inference comparison uses synthetic accessibility data only and does not inject real input.
Times are the median client wall time across eight decisions and do not include the model’s first preparation time.

Final identical-fixture v2 comparison (8 runs each):

| Configuration | Decision median | Output-token median | Conversation creation | Synthetic correct |
| --- | ---: | ---: | ---: | ---: |
| Previous GPU · verbose · grammar constraint | 8.138 s | 28.5 | 3500.5 ms | 6/8 |
| Applied GPU · compact · grammar constraint off | 1.475 s | 7 | 13 ms | 6/8 |

In this comparison, decision time fell by 81.9% (about 5.5×). Early in the experiment the change was 7.790 s → about 1.2 s; the table above is a remeasurement of the final build after title candidates and input guidance were strengthened.

Below is the candidate comparison from before the final remeasurement. Title candidates and prompts were strengthened afterward, so the input size is not identical to the table above.
All used the same model, device, and eight measurements, and each scored 6/8 correct.

| Experiment candidate | Decision median | Result |
| --- | ---: | --- |
| GPU compact + grammar constraint | 5.002 s | Repeated grammar-preparation latency remains |
| GPU compact + MTP, grammar constraint off | 1.454 s | Slower than the default GPU, so not applied |
| CPU 4 threads compact, grammar constraint off | 2.728 s | Decode is faster, but the full response is slower than GPU |
| GPU compact + thinking 32 tokens | 6.671 s | Did not fix the completion-judgment failure |


MTP did not finish measurement because of a native error when run together with the grammar constraint.
MTP with the grammar constraint off did run, but was slower on short responses. It was therefore not applied as the product default.
CPU had higher decode tokens/s, but the full response, including prefill, was faster on GPU.
An experiment that added a 32-thinking-token budget was also slow and did not fix the completion-judgment failure below.

## Accuracy and limits

**The full synthetic quality check did not pass.** Both the previous path and the optimized path were correct on three of the same four case types,
and passed only 6 of 8 runs. When Display was already open and the request was “Open the display settings,”
DONE was missed twice in favor of a child button. Failure reports are preserved with status `quality_failed`.
The same error occurred when the run started in a different order and when a thinking budget was added.

The basis for applying this change is that this small comparison showed no regression on previously correct cases, and a separate real settings-change demonstration passed.
That does not mean every quality check passed. Accuracy validation over a wider range of inputs, models, and apps is still required.
Current screen title candidates are also provided as LLM input, but they are a heuristic based on resource names and are not a verified page ID.
Model decisions are not overwritten with a specific goal string in order to force a test to pass.

A general GoalVerifier is not yet implemented. DONE alone cannot guarantee that the real goal was achieved.
In the real settings demonstration, the test independently checks the UI and the system setting value.
The current user execution loop supports up to eight element clicks in the same app; scroll and text input are not yet wired up.

## On-device application and demonstration

The flow from Korean prompt-window input through Display, Screen timeout, and 2 minutes was executed on the device.
After 3 clicks and 6 input events, the UI and `screen_off_timeout=120000` were checked independently, then restored to the previous `600000`.
The unedited original is **26.84 seconds**; the unedited original of the previous version for the same goal was 53.86 seconds. Recording time includes prompt entry and waiting.

The first decision on the real screen was 5,579 ms on the client (including 3,206 ms of Engine preparation); the next decisions were 1,590 ms and 1,388 ms.
The 1.475-second median on synthetic screens is not first-run time and is not a guaranteed latency for every app.
Forty-five device checks and 60 host checks passed, along with CLICK/DONE inference, cancellation, GPU execution, and permission separation.
The recording was delivered to the user PC as `/home/minjaekim/Downloads/Pixel8Pro-Gemma4-optimized-demo.mp4`.

The APK was incrementally built and installed. The model, GPU disk cache, and AOSP/llama.cpp build caches were preserved.
The default GPU/no-MTP cache path was not changed; separate paths were used only for the new CPU and MTP experiments.
The inference app has a separate UID and has neither internet nor input permission. There is no automatic cloud fallback.

## Reproduction

```bash
bash scripts/build-agent-sdk.sh
python3 scripts/test-litert-gemma4-pixel.py --install-apks \
  --output-dir artifacts/litert-optimization/smoke
python3 scripts/benchmark-litert-pixel.py --variants baseline fast
python3 scripts/benchmark-litert-pixel.py --variants compact mtp cpu fast_mtp fast_cpu
python3 scripts/pixel-prompt-demo.py --optimized
python3 -m unittest discover -s tests
```

Device instrumentation is run one item at a time. Raw synthetic responses for each variant are recorded only in the test report;
product runs do not leave raw prompts or responses in ordinary logs.

- [Final validation result](../../artifacts/litert-optimization/validation.json)
- [Correctness and regression comparison on identical inputs](../../artifacts/litert-optimization/paired-correctness.json)
- [Per-interval comparison result](../../artifacts/litert-optimization/benchmark-summary.json)
- [Previous-path result, including failures](../../artifacts/litert-optimization/baseline.json)
- [New-path result, including failures](../../artifacts/litert-optimization/fast.json)
- [Inference, cancellation, and permission checks](../../artifacts/litert-optimization/smoke/probe.json)
- [Real-task result](../../artifacts/litert-optimization/prompt-demo/validation.json)
- [Unedited original video](../../artifacts/litert-optimization/prompt-demo/raw.mp4)
- [Model, permissions, and installation](on-device-gemma4.md) · [Inference contract](../interfaces/inference.md) · [Document index](../README.md)
