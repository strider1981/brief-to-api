import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.samples import SAMPLES, sample_draft, sample_design
from app.contracts import render, validate
from app.config import settings
from app.llm import Provider


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--max-calls", type=int, default=4)
    args = parser.parse_args()
    results = []
    root = Path(__file__).parent
    if args.live:
        if not settings.gemini_api_key:
            parser.error("Configure GEMINI_API_KEY before an opt-in live evaluation")
        if not 1 <= args.max_calls <= 20:
            parser.error("--max-calls must be between 1 and 20")
        cases = json.loads((root / "datasets/briefs.json").read_text())
        for case in [c for c in cases if c["split"] == "held-out"][: args.max_calls]:
            provider = Provider({"mode": "gemini", "brief": case["brief"]})
            started = time.monotonic()
            try:
                draft = provider.analyse()
                results.append(
                    dict(
                        id=case["id"],
                        status="requires-human-review",
                        draft=draft.model_dump(),
                        source_citations_match=all(
                            not r.source or r.source in case["brief"] for r in draft.requirements
                        ),
                        usage=provider.usage,
                        seconds=round(time.monotonic() - started, 2),
                    )
                )
            except Exception:
                results.append(dict(id=case["id"], status="provider-or-schema-failure"))
        report = {
            "kind": "live-extraction-only",
            "model": settings.gemini_model,
            "results": results,
            "note": "Design quality and benchmark targets are not measured by this extraction-only run.",
        }
        name = "live-extraction.json"
    else:
        for key in SAMPLES:
            draft = sample_draft(key)
            draft.questions[0].answer = "Staff may manage records."
            draft.assumptions[0].status = "accepted"
            spec = render(sample_design(key, draft), draft)
            findings = validate(spec)
            results.append(
                {"sample": key, "valid": not any(f["severity"] == "error" for f in findings), "findings": findings}
            )
        report = {"kind": "deterministic-samples", "results": results, "live_model_tested": False}
        name = "sample-results.json"
    output = root / "reports"
    output.mkdir(exist_ok=True)
    (output / name).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not args.live and not all(r["valid"] for r in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
