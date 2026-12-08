# MAI-UI Technical Report: Real-World Centric Foundation GUI Agents

- Source: [full paper](https://arxiv.org/html/2512.22047v1)
- Version read: arXiv:2512.22047v1
- Category: native mobile model·user queries·MCP·device/cloud
- Compiled: 2026-12-06

## Summary

It trains 2B, 8B, 32B, and 235B-A22B models for GUI execution, requesting information from the user, MCP tool use, and device–cloud collaboration. MobileWorld is presented alongside.

## Motivation

Real users make incomplete requests, and some tasks are inefficient if handled only by operating apps. A performance, cost, and privacy tradeoff also exists between the small model on the device and the large model in the cloud.

## Problem

Visual execution, external tools, and dialogue with the user must be connected in one policy, and when execution goes off track it must be handed to a stronger model together with feedback that carries the cause.

## Challenges

Obtaining successful trajectories, state changes in real apps, sparse reward over a long horizon, and sharing context between models and deciding when to hand off must be solved.

## Solutions

On Qwen3-VL, perception/grounding SFT, navigation SFT, grounding RL, and online navigation RL are applied in sequence. Data are expanded with app manuals, humans, agent rollouts, and rejection sampling. ask_user and mcp_call are included among the actions. The local model is trained as the executor and as a trajectory monitor, and hands off to the cloud with an error summary and shared memory. The hybrid verifier of rules and an MLLM is an evaluator privilege used for training.

## Evaluation

§2–3 were reviewed. The 235B-A22B scores AndroidWorld 76.7% and MobileWorld 41.7%; the 8B scores 70.7% and 24.9%, respectively. MobileWorld overall includes user dialogue and MCP in addition to GUI. 8B online RL moves from 64.7% to 70.7%; standard GRPO is +1.8 pp, and the strengthened curriculum, replay, and repetition handling is +6.0 pp. Expanding from 32 to 512 parallel environments and from a 15-step to a 50-step budget contributes the gains. The training verifier's 83% agreement with humans differs from task SR. The scores and call cost of the native model and of the device–cloud system must also be separated.
