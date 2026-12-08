# AutoDroid: LLM-powered Task Automation in Android

- Source: [full paper](https://arxiv.org/html/2308.15272v4)
- Version read: arXiv:2308.15272v4
- Category: VH text·exploration memory·LLM
- Compiled: 2026-12-06

## Summary

An Android automation system that combines a language model's general knowledge with function and transition knowledge obtained by exploring apps in advance. DroidTask, with 158 tasks across 13 apps, is presented alongside.

## Motivation

The aim is to carry out new instructions on diverse apps without existing developer APIs and without large-scale human demonstration. Automatic analysis fills in for the fact that a language model does not know an app's hidden menus or the next screen.

## Problem

The GUI must be passed to the language model, the knowledge needed for the current task must be retrieved from the app transition graph, and the latency and cost of repeated inference must be reduced.

## Challenges

The full graph cannot be placed in the prompt, and the accessibility tree contains many duplicate nodes and nodes that are not visible. Judging input and termination is harder than clicking, and the reasoning ability of a local small model is also limited.

## Solutions

From a UI transition graph built by random exploration, the functions of UI elements and the paths that reach them are turned into a synthetic task memory. Items with high embedding similarity to the current instruction are retrieved, and the functions of future screens are injected as HTML onclick hints. Merging nodes, compressing the tree, and collecting content by automatic scrolling reduce the set of choices. A local Vicuna is tuned on synthetic data and on part of MoTIF. The information provided includes, besides the screen that is currently visible, prior transition knowledge and content below the current scroll position.

## Evaluation

§3–6 were reviewed. It reports GPT-4 action accuracy of 90.9% and a completion rate of 71.3%. The original paper's primary definition, however, is to predict an action at each ground-truth UI state and to check whether every reference action was matched. That must be distinguished from the final-state success rate of a free online path. The cost of exploring apps in advance, automatic scrolling, and the privilege of access to memory are also conditions of the comparison. Small models are sensitive to whether input/complete data are added, and GUI compression can remove context.
