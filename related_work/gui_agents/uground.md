# Navigating the Digital World as Humans Do: Universal Visual Grounding for GUI Agents

- Source: [full paper](https://arxiv.org/html/2410.05243v3)
- Version read: arXiv:2410.05243v3
- Category: universal visual grounder·planner separation
- Compiled: 2026-12-06

## Summary

UGround is a grounding model that converts a UI element referred to in natural language into screenshot coordinates. SeeAct-V passes an action description from a separate multimodal-LLM planner to UGround.

## Motivation

A common observation path is needed that also works on platforms where HTML or the accessibility tree is incomplete. The aim is to use progress in the planning model and grounding ability independently of each other.

## Problem

Even when the platform, the resolution, and the style of reference change, the same visual grounding module must find small and diverse elements.

## Challenges

Training data that contain only element names do not adequately cover the descriptions of appearance, position, and function that a real planner produces. Resizing to a small image loses text and fine-grained elements.

## Solutions

Visual, positional, and functional referring expressions are synthesized at scale from the correspondence between the web DOM and the screen, and mobile data are added to fill gaps. The scale is about 1.3M screenshots and 10M elements. The original 7B family extends AnyRes and predicts pixel coordinates directly. UGround-V1, based on Qwen2-VL in the revised version, is a separate model. The DOM is not used at execution time, but structural information is used when the data are generated.

## Evaluation

§2–3 and Table 8 were reviewed. ScreenSpot grounding, AndroidControl and Mind2Web offline, and AndroidWorld and Mind2Web-Live online are evaluated as distinct settings. On AndroidWorld, GPT-4o plus the original UGround is 32.8%, and GPT-4o plus UGround-V1-7B is 44.0%. Figures for the original model and for V1 must not be mixed. The ScreenSpot agent setting, which adds the planner's referring expression, also differs from the standard setting that uses the original instruction. Error analysis shows planning errors as the main residual bottleneck, and improving grounding does not resolve every task failure.
