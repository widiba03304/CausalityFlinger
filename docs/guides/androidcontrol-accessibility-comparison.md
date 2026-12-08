# AndroidControl accessibility-input comparison

[Comparison table](../../artifacts/androidcontrol-a11y-20261204/comparison.md) · [Existing evaluation](reference-benchmark-protocol.md)

Under a separate additional condition, 10 existing quantization combinations of Gemma 4 E2B and Qwen3.5 0.8B, 2B, and 4B are evaluated. Each model runs all 1,543 public test episodes and all 8,444 High and Low steps. Predictions and scoring artifacts from the existing [InfiGUI-R1 reference run](../../artifacts/reference-protocol-20261203/report.md) are used read-only.

The same screenshots, instructions, full prior-action history, model weights, generation settings, action format, coordinate system, and scoring function are used. Only the accessibility information for that step is added to the model input. The original extraction cache is joined by `episode_id` and `step`, and the RGB pixels of the original and reference images are checked for an exact match. Frames that the reference implementation resized receive the same transform before the pixels are compared, and region coordinates in the tree are scaled by the same ratio. The current action ground truth and candidate boxes used for scoring are not placed in the input.

From meaningful nodes visible on screen, parent relationships, class, region, state, and text, description, hint, and resource ID are extracted. Named actionable targets and on-screen text are sorted first, and at most 96 are used as candidates. Within the existing text-input limit of 6,500 tokens, at most 1,800 tokens are allocated to the tree. When the limit is reached, only the tree is reduced, and the number of nodes actually included is recorded. These results are the accessibility-input comparison condition that uses the InfiGUI-R1 scorer.

The comparison table shows Full Step SR and the score difference (percentage points) for each model and instruction level. The machine-readable comparison file includes Type Match, Grounding, and the number of steps whose real tree contained nodes. A score difference is shown only when all 8,444 steps of that condition have completed.

The accessibility-addition condition runs on physical GPUs 6 and 7. Qwen runs on GPU 6, and after the existing Gemma job on GPU 7 finishes, the remaining Qwen conditions are also processed on GPU 7. In the accessibility-evaluation-only Vulkan container on GPU 7, High and Low are each split into two ranges and evaluated by four Gemma engines. The same episode and step are evaluated only once at each level, and results are merged per level. CUDA run records keep the physical GPU number, UUID, and runtime ordinal. The inference socket and artifacts are kept separate from the existing evaluation, and a restart resumes from saved predictions. Inference used for the initial check is not included in the scores of this evaluation.

[Document index](../README.md)
