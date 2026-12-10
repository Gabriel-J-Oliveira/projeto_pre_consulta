"""Offline E1 examples and reproducible schema/fixture export."""
import argparse
import json
from pathlib import Path

from .examples import evaluation_cases, examples, negative_examples
from .specifications import SCHEMAS
from .validation import validate, validate_pair


def main():
    parser = argparse.ArgumentParser(description="Validate/export the offline E1 specifications.")
    parser.add_argument("--export", type=Path, help="Explicit destination for generated schemas and fixtures.")
    options = parser.parse_args()
    samples = examples()
    for payload in samples.values():
        validate(payload)
    for operation in ("evaluate_answer", "next_question", "extract_structured", "build_summary"):
        validate_pair(samples[f"ai.v2/{operation}.request"], samples[f"ai.v2/{operation}.response"])
    validate_pair(samples["document.v1/process.request"], samples["document.v1/process.result"])
    validate_pair(samples["outbound.v1/send"], samples["outbound.v1/receipt"])
    if options.export is not None:
        schemas = options.export / "schemas"
        fixtures = options.export / "fixtures"
        schemas.mkdir(parents=True, exist_ok=True)
        fixtures.mkdir(parents=True, exist_ok=True)
        for version, specification in SCHEMAS.items():
            (schemas / f"{version}.schema.json").write_text(
                json.dumps(specification, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for name, value in (("valid.json", samples), ("invalid.json", negative_examples()),
                            ("evaluation-cases.json", evaluation_cases())):
            (fixtures / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                                         encoding="utf-8")
    print(f"E1: {len(SCHEMAS)} contracts, {len(samples)} valid DTOs, six correlated pairs.")
    print("No Django, database, network, WhatsApp, model or publication service invoked.")


if __name__ == "__main__":
    main()
