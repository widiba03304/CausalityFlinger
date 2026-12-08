# AndroidEnv: A Reinforcement Learning Platform for Android

- Source: [paper](https://arxiv.org/html/2105.13231v1)
- Version read: arXiv:2105.13231v1
- Category: RL environment based on real Android
- Compiled: 2026-12-06

## Summary

A general-purpose RL platform that runs the Android OS as-is and provides pixel observations together with low-level touch control. Games and ordinary apps are handled through the same interface. A fixed success-rate benchmark for natural-language mobile tasks is not itself the core of the work.

## Motivation

The goal is to learn a general policy from interaction similar to a real device, without a different API or a reimplemented environment for each app. Reusing Android's app ecosystem yields a variety of visual, temporal, and control tasks.

## Problem

Android is not a simulator that pauses to match the agent's calls. While the OS keeps running, observation, action, reward, and reset interfaces must be provided consistently.

## Challenges

Coordinates, how long a touch is held, and the moment a finger lifts all carry meaning. The time of observation and inference delay affect the outcome of an action, and a reward signal that judges the app's actual goal is also required.

## Solutions

The dm_env interface exposes screenshot-centered observations, TOUCH, LIFT, and REPEAT, and normalized coordinates. Wrappers can construct grid actions or taps. An external task configuration connects app launch and initialization with events based on logs and accessibility. A time-limit wrapper regulates the call rate, but it does not turn the OS into lockstep. This shows why, in this project, the timing from input injection through screen update is a separate observation axis.

## Evaluation

The platform and baseline experiments in Sections 3–5 were reviewed. The initial task collection includes more than 100 tasks across about 30 apps, and DDPG, D4PG, and MPO, together with DQN, IMPALA, and R2D2, are compared on six representative games. Return is normalized by human score, and continuous and discrete action spaces are configured separately. Some games are learned, but not every game is solved. Game return should not be read as a mobile-task success rate, and the internal signals used to configure tasks are not all supplied as the default agent observation.
