# OpenMobile-2: Building Versatile Mobile Agents with Scalable Environments and App-Native Tools

- Source: [full paper](https://arxiv.org/html/2610.14157v1)
- Version read: arXiv:2610.14157v1, 2026-10-09
- Category: environment scaling·SFT/RL·GUI+app tools
- Compiled: 2026-12-06

## Summary

It builds diverse execution environments and public training data, and trains a mobile agent that mixes GUI actions with app tools. The 9B and 27B model families are evaluated, and the environment itself is documented separately in benchmarks/mobilegym_plus_plus.md.

## Motivation

The authors argue that the performance limit of public agents comes from a restricted set of apps and from interaction data that are not public, as well as from model size. They also test whether app-native tools whose functions are clearly defined can complement the GUI.

## Problem

Diverse and long trajectories whose success has been verified must be collected, and the policy must generalize to apps, tools, and real devices that were not seen in training.

## Challenges

Exploring public apps is expensive, and successful trajectories are mixed with repetitive and meaningless actions. The GUI and the tools have different advantages, so the policy must learn when to use each, and the effect of environment diversity must be separated from a simple increase in the amount of data.

## Solutions

Using the global and local structure of an app state–action graph, Gemini-3.1-Pro-Preview generates instructions and trajectories. Success is selected by a vision-language-model judge on the emulator and by a programmatic verifier on the simulator. Of 11.6K demonstrations, 1.7K are hybrid, and there are more than 2K executable reinforcement-learning tasks. After 5 epochs of SFT, RL is run on 512 tasks from the hybrid checkpoint. GUI-only observation is raw pixels, and the tools add selected business operations of the app.

## Evaluation

§4–5 were reviewed. It reports 27B AndroidWorld 67.1% → 79.9%, MobileWorld 50.4%, and SPA-Bench L3 31.9% → 59.6%. The last figure is the real-device L3 condition. On the MobileWorld MCP condition that was absent from training, hybrid SFT reaches 45.0% for the 27B model, and GUI-only SFT reaches 35.0%. App diversity is analyzed at a fixed budget of 2K trajectories. The gain from reinforcement learning concentrates on tasks close to the training environment, and it does not appear equally on every benchmark. For this project, a comparison is needed that separates the extra information a tool provides from the control privilege it grants.
