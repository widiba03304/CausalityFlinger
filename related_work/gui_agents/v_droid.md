# V-Droid: Advancing Mobile GUI Agent Through Generative Verifiers

- Source: [full paper](https://chrisplus.me/assets/pdf/mobicom26-vdroid.pdf)
- Version read: MobiCom 2026 published PDF; DOI 10.1145/3795866.3796681
- Category: accessibility XML·finite candidate actions·preference-trained verifier
- Compiled: 2026-12-06

## Summary

Instead of generating the next action as long text, it enumerates the actions possible in the current UI and scores them with a small verifier. After selecting the top candidate, it fills in only the required strings and then executes.

## Motivation

Direct generation by a small model has trouble getting the action and the coordinates right together, and decoding latency is high. The aim is to use a structure in which comparison and selection are easier than generation.

## Problem

Candidates that are actually executable must be constructed without omissions, candidates favorable to the goal must be distinguished reliably, and preference data for training the verifier must be collected.

## Challenges

Elements absent from accessibility drop out of the candidate set, and restricting continuous gestures to a discrete list reduces expressiveness. An untrained Yes probability does not match action utility, and several candidates can receive similar scores.

## Solutions

Clickable, long-clickable, scrollable, and editable nodes in the accessibility XML are turned into candidates, and home, back, wait, open, complete, and similar actions are added to fill gaps. P3 pairwise process preference is trained into a Llama-3.1-8B-based verifier. Candidate scores are computed with batch prefill and a prefix KV cache, and input, open, and answer use a separate completion. Reverse actions from incorrect states and entropy-based human intervention extend the data to more than 90 apps and 110K pairs.

## Evaluation

§3–6 were reviewed. It reports AndroidWorld 59.5%, AndroidLab 38.3%, and MobileAgentBench 49.0% SR. The 0.7 seconds is decision latency, a full step is 4.3 seconds, and both are measured on two 4090s. Latency is measured on 20 sampled tasks, and baseline SRs reuse each original paper's reported numbers. AndroidWorld is designed as in-domain, and the other two as OOD with those apps held out of training. This verifier scores candidate actions before execution; it is not an independent evaluator that confirms success after actual execution. Incomplete accessibility and limits of image understanding are the main residual failures.
