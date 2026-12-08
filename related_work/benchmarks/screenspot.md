# ScreenSpot — GUI Grounding Benchmark Proposed in the SeeClick Paper

- Source: [paper](https://arxiv.org/html/2401.10935v2)
- Version read: SeeClick, arXiv:2401.10935v2 (2024-02-23)
- Category: static grounding · mobile, desktop, and web
- Compiled: 2026-12-06

## Summary

A benchmark that finds, on the screen, the location of a UI element specified in natural language. It is not an independent paper; it was proposed in Section 4 of the SeeClick paper. It evaluates the ability to find a target element on a screen separately from the ability to plan and execute over several steps.

## Motivation

Existing GUI evaluation depends on structured data that differs by platform, and it is skewed toward older Android screens. Comparing agents that operate from a screenshot alone requires a separate grounding test that covers recent platforms and elements that are not text.

## Problem

The model predicts the click coordinates that correspond to an input screenshot and an instruction. A prediction counts as correct when the model's coordinates fall inside the bounding box of the answer element specified by a person.

## Challenges

An icon or widget with no text requires the meaning to be inferred, and the same shape can have a different function depending on context. A change of platform, and precise localization of a small element, are difficult, and grounding ability on natural images does not transfer to a GUI unchanged.

## Solutions

More than 1,200 instructions and answer regions are attached to more than 600 screenshots. The set includes Android and iOS, Windows and macOS, and the web, and it classifies text separately from icons and widgets. People select common apps and common operations, and collection is done so as to reduce overlap with existing training material.

## Evaluation

Against Sections 4–5.1 and Table 1, SeeClick's overall click accuracy is **53.4%**, CogAgent's is 47.4%, and GPT-4V's is 16.2%. In the mobile portion of SeeClick, text is 78.0% and icons and widgets are 52.0%. The overall average is not Android-only performance, and the benchmark does not evaluate task success, app operation, or recovery. Later ScreenSpot-v2 and ScreenSpot-Pro results are kept distinct by version.

Project connection: a suitable setting for comparing a process that finds, in pixels, the element chosen by the same planner with a process that finds it by an accessibility ID. Success on the overall goal uses a separate execution evaluation, such as AndroidWorld.
