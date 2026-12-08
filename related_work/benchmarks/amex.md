# AMEX — Android Multi-annotation Expo Dataset for Mobile GUI Agents

- Source: [paper](https://arxiv.org/html/2407.17490v2)
- Version read: arXiv:2407.17490v2 (2025-05-29)
- Category: multi-level Android annotation · grounding, function description, and trajectory
- Compiled: 2026-12-06

## Summary

An Android dataset that provides not only the location of a UI element but also a description of its function in context and a long action trajectory. It collects more than 104K screenshots from 110 apps, and trains SphAgent, based on SPHINX, on this data.

## Motivation

Training only on icon type or on coordinates does not reveal well enough what that element does on the current screen. Existing demonstrations can be short, and a location extracted from XML can be inaccurate, so supervision that connects an understanding of function with execution is needed.

## Problem

The dataset builds the annotations needed to understand a screen, find the elements that can be interacted with, and decompose a natural-language task into several actions. The problem is to represent the actual affordance and function, rather than the appearance class of the original icon.

## Challenges

A compound element that combines an image and text is hard to define by a single appearance class. XML and the screenshot fall out of alignment, and horizontally and vertically scrollable regions matter. Domain shift between datasets arises from app versions and from differences in how people operate the device.

## Solutions

Level I is the regions of clickable and scrollable elements. Level II is the screen state and a description of each element's function. Level III is a complex instruction and a chain of GUI actions. Screenshots and XML are gathered from human operation and from automatic exploration, and locations are refined by people. Function descriptions produced by GPT and Gemini are checked by people as well. SphAgent is a model that uses the screenshot at execution time.

## Evaluation

The figures are taken from Section 4 and Tables 3–6. On the mobile icon and widget portion of ScreenSpot, SphAgent is reported at **72.6%**. On AndroidControl, a swap experiment that keeps the training amount at 178K moves high-level overall from 49.8 to 52.8 and low-level from 75.8 to 77.7; the 712K condition that adds all of AMEX reaches 61.7 and 84.2 respectively. Overall on AITW moves from 76.28 to 78.72. The condition that holds training amount fixed must be distinguished from the condition that expands it. The paper states explicitly that online evaluation on AndroidWorld was not completed, so these numbers are not read as a live success rate.

Project connection: a directly related case that tests whether the extra information of a function description is useful. Evidence of system execution can be compared with this kind of semantic annotation on a separate axis.
