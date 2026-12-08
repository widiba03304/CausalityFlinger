# MoTIF — Mobile App Tasks with Iterative Feedback

- Source: [paper](https://arxiv.org/html/2104.08560v1)
- Version read: arXiv:2104.08560v1 (2021-04-17)
- Category: static Android demonstration data · task feasibility
- Compiled: 2026-12-06

## Summary

A dataset that annotates whether a natural-language request on a mobile app is actually feasible. Besides the screen, the view hierarchy, and the action coordinates, it provides the reason a request is infeasible and a follow-up question. The experiments in this version focus on **classifying whether a request is feasible**, rather than on the success rate of automatic control.

## Motivation

Existing vision-and-language data assume that the command can be carried out, or they use a restricted environment. A real user requests a function the app does not have, a request with missing information, or a request that needs a precondition, so the agent needs information with which to decide whether to keep executing or to check with the user.

## Problem

Given a natural-language request and a history of exploring the app, the model predicts whether the task is feasible. Infeasible cases are further divided into an unsupported function, ambiguity or missing information in the instruction, and a case that looks possible but for which no method or precondition could be found.

## Challenges

A request can be infeasible even when it is related to the topic of the app, so a simple judgment of relatedness does not solve the problem. One screen cannot reveal the functions of the whole app, and the meaning of several screens must be integrated in time order. Infeasible requests also appear in apps that real users have already explored.

## Solutions

Crowd workers freely write instructions on 125 apps; similar instructions within an app category are clustered and then tried on other apps as well. Each attempt collects the screen, the tree, the coordinates, a post-hoc feasibility questionnaire, and a follow-up question. The reference model feeds the task text and features of the tree and the image into an MLP, and it compares concatenation, averaging, and an LSTM as ways to aggregate over time.

## Evaluation

The figures follow Sections 3–6 of the paper and Tables 1–3. The analysis covers more than 6.1K instructions and 4,667 demonstrations over 480 task–app pairs, with 500 demonstrations held out as the test set. With infeasible as the positive class, the best F1 is **37.3**, for task text plus Screen2Vec plus an LSTM. This experiment uses, as input, the whole of a human exploration that is close to a correct solution, so it differs from the performance of a real agent that explores while it judges. Figures in later literature, such as 4,707 demonstrations, are not mixed with the figures of this early version.

Project connection: a task must not be judged impossible merely because a failure log exists. This is reference material for separating a lack of knowledge, an obstacle to execution, and impossibility of the request itself.
