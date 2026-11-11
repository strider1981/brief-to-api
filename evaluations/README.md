# Evaluation

`python evaluations/run.py` checks the three recorded sample contracts with the same renderer, OpenAPI validator and Spectral rules as the app. It writes `reports/sample-results.json`. This is deterministic integration verification, not a model benchmark.

The original 20-case dataset separates development and held-out briefs, with expected operations, critical questions, and business rules for human review. Do not tune prompts on the held-out cases.

For a limited live experiment, configure `.env` then run `python evaluations/run.py --live --max-calls 4`. This is explicitly opt-in and caps model requests. It does not assume a free model is available. Each case needs an extraction call and, after human decisions, a design call; model outputs that require decisions are retained for review rather than auto-approved. Reports omit the API key. Review extracted facts, citations, operations and question quality manually.

For a release benchmark, obtain reviewed decisions for each held-out case and run three repetitions. Publish raw validity, repair frequency, requirement coverage, latency and token usage, plus manual correctness judgements. Cost estimates require the actual provider/model pricing; no cost or accuracy values are fabricated in sample reports. The 90% target in the plan remains a target until measured.
