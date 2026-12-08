# Rico: A Mobile App Dataset for Building Data-Driven Design Applications

- Source: [paper](https://ranjithakumar.net/resources/rico.pdf)
- Version read: UIST 2017 published paper
- Category: corpus of screens, view hierarchies, and exploration trajectories
- Compiled: 2026-12-06

## Summary

A design dataset that collects the visual and structural UI of Android apps at large scale. By the paper's figures it provides 9,772 apps, 27 categories, 72,219 unique screens, and 10,811 human exploration trajectories. It is foundation data for later GUI understanding and grounding research, rather than a success-rate benchmark for agents that carry out natural-language instructions.

## Motivation

UI design research had remained limited to a few examples and to manual analysis. The aim is to turn the diverse screens of real apps into data that can be browsed and processed by machines, in support of design search and layout learning.

## Problem

Logins, form entry, and per-app content make it hard for automatic exploration alone to reach an app's deeper screens. Relying on people alone, in turn, makes collection expensive and the range of exploration uneven.

## Challenges

Near-duplicate screens produced by dynamic content and scrolling must be removed. The screen image must be preserved together with the UI hierarchy, the interactions, and the screen transitions, and personal accounts and per-app exceptions must be handled.

## Solutions

Human exploration is replayed to get past the initial barrier, and automatic exploration then expands the branches. Screenshots, an augmented view hierarchy, and gesture and animation information are collected, and screens are merged using structural cues such as resource-id. An autoencoder representation of layout images, simplified into text and non-text regions, is trained to demonstrate visual search. In this project it can serve as prior work on the complementary relationship between screenshots and hierarchy information, and on judging whether two screens are the same.

## Evaluation

The collection, coverage, and retrieval experiments in Sections 3–5 were reviewed. On duplicate judgment over 1,044 screen pairs from 12 apps, it reports a false-positive rate of 6% and a false-negative rate of 3%. In a coverage experiment on 10 apps, mixed exploration secured about 40% more UI than humans alone. That figure is collection coverage, not task success. The current distribution site's labeling of about 66K screens and 9.3K apps must not be mixed with the paper's original scale. Because this is a static corpus of past app versions, current app execution performance cannot be measured directly from it.
