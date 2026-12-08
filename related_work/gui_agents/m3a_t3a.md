# M3A and T3A — AndroidWorld's Multimodal and Text Baselines

- Source: [full paper](https://arxiv.org/html/2405.14573v5)
- Version read: arXiv:2405.14573v5
- Category: accessibility/vision combination · ReAct/Reflexion · execution history
- Compiled: 2026-12-06

## Summary

M3A in the AndroidWorld paper generates an action from the goal, the screen, and the accessibility elements, compares the state before and after the action, and passes a summary on to the next decision. The text-only variant commonly called T3A uses the accessibility representation. These are agent configurations inside AndroidWorld, not an independent paper.

## Motivation

In a mobile setting, the effect of an action must be checked and mistakes must be recovered from, beyond merely reading the screen. The work checks how the performance of a web agent carried over unchanged differs from a decision loop fitted to Android.

## Problem

The next action is chosen from the current state, and after execution the agent infers whether the expected change occurred and then revises the later plan. The effects of visual and structural observation, of reflection, and of operating guidelines are compared.

## Challenges

Precise text editing and sliders, long press, remembering content after a scroll, and recovering from a wrong input are difficult. The agent also misjudges tasks that show no visual change, and tasks whose completion condition only needs to be checked.

## Solutions

ReAct-style action generation is combined with Reflexion-style summaries after the fact. The agent uses a raw screenshot, a set-of-mark screenshot with numbers attached, and the accessibility elements, and it emits a JSON action by element index or by coordinates. From the action that was actually taken, the reason for it, and the UI before and after, it summarizes the intent, success or failure, the cause, and follow-up advice, and places that summary in the history. M3A-Simple is a comparison condition with the guidelines and the reflection reduced.

## Evaluation

On the basis of §4.1–4.3, Appendix E, and Table 3, the best result of the full M3A family on AndroidWorld is **30.6%**, and Simple is **19.8%**. Set-of-mark input and multimodal input are not always better than accessibility text alone, and on MobileMiniWoB++ the effect of the observation method shows up differently. Mean task time is about 3.9 minutes for the multimodal agent and about 2.5 minutes for the text-only agent. The figures follow the original paper's models and budget, and they are kept distinct from later results of implementations that share the same name.

Project connection: because before-and-after observation and a summary of the outcome are already performed, a comparison that says "result verification is being added for the first time" is inaccurate. An experiment is needed that adds input delivery, app processing, and frame evidence on top of an effect inferred visually.
