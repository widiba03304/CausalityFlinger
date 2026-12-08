# Mobile-Agent: Autonomous Multi-Modal Mobile Device Agent with Visual Perception

- Source: [full paper](https://arxiv.org/html/2401.16158v2)
- Version read: arXiv:2401.16158v2
- Category: visual tools·single-VLM planning·self-correction
- Compiled: 2026-12-06

## Summary

It operates mobile apps by combining GPT-4V's understanding of the screen with OCR and icon detection. It plans the next action from past actions and the current screenshot, and corrects its own wrong actions.

## Motivation

A vision-language model can explain what a screen means, but it is weak at emitting accurate coordinates. The aim is to build a visual execution path that does not depend on a UI tree.

## Problem

A click target expressed in natural language must be connected to actual coordinates, and the requirements of a complex instruction must be kept until the end of execution.

## Challenges

Duplicate text, similar icons, hallucination of elements that are not present, invalid clicks, and missed goals all occur.

## Solutions

OCR supplies text coordinates, and Grounding DINO together with CLIP turns an icon description into a location. Duplicate text is resolved by showing a crop and selecting again. Planning uses an Observation–Thought–Action format and the action history, and the agent retries when the screen does not change or a wrong page appears. Before it finishes, it checks again whether every requirement has been met. The extra information is the output of visual-perception tools, not Android's internal state.

## Evaluation

§2–3 were reviewed. Mobile-Eval builds clear, compound, and abstract instructions for 10 common apps and for tasks that cross apps. Besides task success, it reports separately a process score, step efficiency relative to a person, and the fraction of reference steps that were completed. The paper body states some completion-related figures differently from one another, so the promotional figure of about 90% is not used as a single success rate. The set is a small in-house collection of tasks with manual step scoring, and it is not the same evaluation as the harder set of 88 instructions newly created for the later Mobile-Agent-v2.
