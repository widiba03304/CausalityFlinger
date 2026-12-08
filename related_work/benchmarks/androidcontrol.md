# AndroidControl — On the Effects of Data Scale on UI Control Agents

- Source: [paper](https://arxiv.org/html/2406.03679v6)
- Version read: arXiv:2406.03679v6
- Category: static demonstrations · high- and low-level instructions · data scale and generalization
- Compiled: 2026-12-06

## Summary

It collects 15,283 demonstrations, 14,548 unique tasks, and 833 apps, and analyzes how data scale affects in-domain/OOD performance and high- and low-level instruction performance.

## Motivation

It is unclear whether collecting more data and fine-tuning is enough, by itself, to build a reliable UI agent. Forming a plan and grounding on the screen differ in the knowledge they require and in how hard they are to generalize, so the two must be measured separately.

## Problem

The next action is predicted under a high-level condition that receives only the overall user goal, and under a low-level condition that also receives a human instruction for each step. The effect of more training is measured on new apps, new tasks, and new app categories.

## Challenges

Each screen has a long accessibility representation of about 200 elements, a small number of task-step errors lowers overall success, and UIs differ across apps. Offline evaluation on the reference screen does not fully reflect alternative paths or the ability to recover on one's own.

## Solutions

Twenty annotators collect screenshots, accessibility trees, actions, and high- and low-level instructions, using physical Pixel phones and a web control tool. The agent in the original paper uses an accessibility representation of type, text, description, bounds, and state, instead of an image, together with previous action history. The training amount and rank of PaLM-2S LoRA are varied and compared with zero-shot and few-shot. IDD is distinguished from app-unseen, task-unseen, and category-unseen tests, and these sub-splits can overlap.

## Evaluation

Against Sections 3–4 and Tables 3–5, the training set is 13,604 episodes. On IDD of Random-500, LT-all-r64 reaches step accuracy of HL **71.5%** and LL **86.6%**. The same model on full IDD scores 70.8 and 83.2, so the sample conditions are kept distinct. As the amount of training grows, OOD also improves, but the gap with IDD widens. The millions of episodes required for 95% and 99% are an extrapolation from a fit, not a result that was actually achieved. The limitation is fine-tuning of a single model family and offline evaluation.

Project connection: a core reference for separating screenshot from tree, and high-level instructions from low-level instructions. The accessibility baseline of the original paper and the later evaluation protocols for visual models are not treated as the same condition.
