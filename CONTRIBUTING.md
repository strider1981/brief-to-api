# Contributing

Use original or appropriately licensed fictional briefs. Keep secrets and generated local data out of commits. Start in sample mode; paid API access is not required.

Before submitting changes, run Python tests, Ruff, mypy, the frontend build and deterministic evaluation. Include tests for changed business behaviour and describe the limits of any model evaluation. Keep model prompts versioned; update PROMPT_VERSION when changing their behaviour.

Do not add public hosting, generated-code execution, arbitrary URL fetching or real booking side effects without a separate design review. Report security issues privately to the repository owner rather than including secrets in public issues.
