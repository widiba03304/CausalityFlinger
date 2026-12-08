# AppAgent: Multimodal Agents as Smartphone Users

- Source: [full paper](https://arxiv.org/html/2312.13771v3)
- Version read: arXiv:2312.13771v3
- Category: screenshot+XML identification·exploration documents
- Compiled: 2026-12-06

## Summary

A GPT-4-based system that builds a document of what each UI element does, either by exploring the app itself or by watching a human demonstration, and then carries out instructions with reference to that document.

## Motivation

Even when a general vision-language model understands the screen, the procedures differ from app to app, and the actual effect of an element is hard to know. The aim is to acquire how to use an app from experience, without a separate app API.

## Problem

Functions of individual elements must be accumulated from past interaction, and a description matched to the current screen must be supplied so that it leads to stable actions.

## Challenges

Accurate coordinate output from a vision-language model is difficult, and exploring unrelated screens at random raises the cost. Tasks also exist, such as image editing, for which the meaning of success is subjective.

## Solutions

The environment receives a screenshot and the XML of interactive elements, creates identifiers, and displays them on the screen. It must therefore be distinguished from a raw screenshot-only condition. Functions such as tap, long press, swipe, and text entry are used. The effect is documented from the screens before and after an action, and at deployment the loop of observation, reasoning, action, and a summary of the history is repeated. A human demonstration limits the range of exploration to the core functions.

## Evaluation

§3–4 were reviewed. The work covers 10 apps in total, but the quantitative success rate is reported for 45 tasks on the 9 apps excluding Lightroom. Exploration is at most 40 steps, and the execution evaluation is 10 steps. Gains are checked by comparing, in stages, a simple action space against documents built automatically and documents built from demonstration. Lightroom is evaluated separately by a subjective quality ranking of 5 images, and that ranking must not be combined with the success rate. When a later benchmark's reproduction of AppAgent leaves out the prior exploration, the input information differs from that of the original system.
