# Ferret-UI: Grounded Mobile UI Understanding with Multimodal LLMs

- Source: [full paper](https://arxiv.org/html/2404.05719v1)
- Version read: arXiv:2404.05719v1
- Category: mobile screen understanding·referring/grounding·AnyRes
- Compiled: 2026-12-06

## Summary

An MLLM that supports referring to regions of a mobile screen, finding elements, and understanding functions and relations. The first Ferret-UI is a UI perception and reasoning model, short of a complete long-horizon autonomous execution agent.

## Motivation

Models built for ordinary natural images do not handle tall portrait screens and very small text and icons well. The aim is to strengthen screen understanding for accessibility and for subsequent UI interaction.

## Problem

Referring, which explains the meaning of a specified region, and grounding, which finds a specified element, must be handled in one model.

## Challenges

Loss from resizing, confusion among adjacent small characters, relations among overlapping widgets, and annotation noise produced by a visual detector are the problems.

## Solutions

It uses Ferret's hybrid region representation and a spatial-aware sampler. The full image and two crops matched to the screen aspect ratio are encoded together. From RICO and Spotlight Android data and from iPhone data, it builds elementary tasks such as OCR, icon and widget classification, and find-text, find-icon, and find-widget, plus GPT-based advanced QA. Training uses 250K instruction samples in total.

## Evaluation

§3–5 were reviewed. The evaluation mixes Screen2Words and WidgetCaption CIDEr, tap F1, referring accuracy, grounding at IoU > 0.5, and advanced answer scores. These cannot be converted into a single task SR. For cost reasons, GPT-4V uses a subset of 100 examples, and one condition gives it auxiliary input that marks candidate grounding boxes. AnyRes shows a gain on small elements, but incorrect annotations and the problem of understanding composite widgets remain. This paper did not verify completion of online Android episodes.
