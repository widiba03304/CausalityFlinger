# SeeClick — Harnessing GUI Grounding for Advanced Visual GUI Agents

- Source: [full paper](https://arxiv.org/html/2401.10935v2)
- Version read: arXiv:2401.10935v2 (2024-02-23)
- Category: screenshot-based · grounding pre-training · task-specific fine-tuning
- Compiled: 2026-12-06

## Summary

A visual GUI agent that further trains Qwen-VL on GUI grounding data and generates click and typing actions from a screenshot and natural language. It introduces ScreenSpot alongside, and it tests whether better grounding is connected to navigation performance on mobile and on the web.

## Motivation

HTML, the DOM, and the Android view hierarchy are not always available, they are long, and they do not adequately convey icons and visual layout. Using the screen as a common observation format can reduce dependence on observation and action interfaces that differ by platform.

## Problem

The work narrows the gap between a general vision-language model's ability to describe a screen and its ability to name accurate coordinates in practice. The next action must be chosen from the high-level task and from the history of previous actions, and the target location must be grounded inside the screenshot.

## Challenges

Small widgets, icons that contain no text, dynamic layouts, and complex web screens are difficult. If a data split shares instructions across the two sides, the measured performance can be memorization of repeated demonstrations. Grounding ability by itself also does not produce a finished multi-step policy.

## Solutions

Text, attributes, and locations of web elements are collected automatically, and a reverse OCR task is added. Mobile widget captioning is inverted into an instruction→coordinate task, and RICO, screen summaries, and general visual-instruction data are mixed to form about 1M training examples. LoRA is applied to the Qwen-VL visual encoder and to the language model, and the model is then fine-tuned on the corresponding training splits of MiniWob, AITW, and Mind2Web.

## Evaluation

The figures are taken from §3–5 and Tables 1–5. ScreenSpot is 53.4%. On the instruction-based split of AITW, per-screen action matching is **59.3%** and click accuracy is 66.4%. AITW uses an instruction-wise split so that repeated trajectories of a single instruction are not mixed between train and test. MiniWob separates the overlapping sets of 35 tasks and of 45 tasks, and aggregates the execution success rate over 50 seeds per task. The Mind2Web step score and the AITW action match are not success rates on live mobile tasks. Complex actions such as drag and double-click are limited in scope.

Project connection: this is a baseline that operates from vision alone, without XML. When extra accessibility and runtime information is supplied, the effect of changing how the model is trained must be separated from the effect of changing what it observes.
