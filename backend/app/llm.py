import json
import time
from .config import settings, ROOT
from .models import RequirementsDraft, ApiDesign
from .samples import sample_draft, sample_design

PROMPT_VERSION = "1.0.0"


class Provider:
    def __init__(self, project):
        self.project = project
        self.usage = []

    def structured(self, schema, task, payload):
        from google import genai
        from google.genai import types

        if not settings.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is missing. Configure .env or choose sample mode.")
        prompt = (ROOT / "backend/app/prompts" / f"{task}.txt").read_text(encoding="utf-8")
        start = time.monotonic()
        # No automatic retries: a job is capped at extraction or 1+max_repairs calls.
        with genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                timeout=settings.provider_timeout_seconds * 1000, retry_options=types.HttpRetryOptions(attempts=1)
            ),
        ) as client:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=json.dumps(payload),
                config=types.GenerateContentConfig(
                    system_instruction=prompt,
                    temperature=0.2,
                    max_output_tokens=14000,
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        meta = response.usage_metadata
        self.usage.append(
            dict(
                model=settings.gemini_model,
                seconds=round(time.monotonic() - start, 2),
                input_tokens=meta.prompt_token_count if meta else None,
                output_tokens=meta.candidates_token_count if meta else None,
            )
        )
        if not response.text:
            raise ValueError("The model returned no usable output. It may have refused the request.")
        return schema.model_validate_json(response.text)

    def analyse(self):
        if self.project["mode"] == "sample":
            return sample_draft(self.project["sample"])
        return self.structured(RequirementsDraft, "requirements", {"brief": self.project["brief"]})

    def design(self, draft, previous=None, errors=None):
        if self.project["mode"] == "sample":
            return sample_design(self.project["sample"], draft)
        return self.structured(
            ApiDesign,
            "design",
            {"requirements": draft.model_dump(), "previous_design": previous, "validation_errors": errors or []},
        )
