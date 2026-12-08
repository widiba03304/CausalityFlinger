# ScreenSpot-Pro — GUI Grounding for Professional High-Resolution Computer Use

- Source: [paper](https://arxiv.org/html/2504.07981v1)
- Version read: arXiv:2504.07981v1
- Category: static professional desktop grounding · visual search
- Compiled: 2026-12-06

## Summary

A benchmark that locates a small instructed UI element on a full high-resolution screen of professional software. It includes 1,581 instructions and screens, 23 apps, and 3 operating systems, and it proposes the ScreenSeekeR search baseline.

## Motivation

Grounding performance on ordinary mobile and web screens, and on cropped regions, does not sufficiently show the ability to handle small targets in complex CAD, development, video, and analysis tools.

## Problem

The target location is predicted from a natural-language instruction and a high-resolution screenshot. The benchmark analyzes how screen resolution and a relatively small target limit existing grounders.

## Challenges

Target area averages 0.07% of the screen, and several windows, panels, and external tools are mixed together. Simply zooming in can magnify a wrong first prediction, and cropping without care loses the context of the target.

## Solutions

Experts with at least five years of use record real work screens and the answer regions, and several annotators review the instructions and the boxes. Training-free baselines compare repeated zoom, narrowing, and ReGround. In ScreenSeekeR, a GPT-4o planner proposes promising regions and nearby elements, the grounder's candidates are scored and passed through NMS, and the search narrows recursively until it finds the final coordinates.

## Evaluation

Accuracy is the rate, from Sections 3–5, at which the predicted point falls inside the answer box. ScreenSeekeR is reported to raise OS-Atlas-7B's direct grounding from **18.9%** to **48.1%**. The gain does not require training, but it spends extra planner calls, knowledge, and search cost, so it is not a comparison at the cost of a single inference. The paper's phrase "254% relative improvement" can confuse the ratio 48.1/18.9 with the relative increase, so the original accuracies are recorded here. This is not an Android execution benchmark.

Project connection: a design reference for separating the effect of added information from the effects of cropping and of extra inference budget.
