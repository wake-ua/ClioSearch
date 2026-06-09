from __future__ import annotations

from io import StringIO
from pathlib import Path
import os

import pandas as pd
from openai import OpenAI

BASE_DIR = Path(__file__).resolve().parent.parent
PROMPT_PATH = BASE_DIR / "prompts" / "metadata_prompt.txt"

OUTPUT_COLUMNS = [
    "schemaName",
    "title",
    "datatype",
    "description",
    "sampleValue",
]

ALLOWED_DATATYPES = {
    "string",
    "integer",
    "number",
    "float",
    "boolean",
    "date",
    "datetime",
    "timestamp",
    "geometry",
}

def load_prompt(csv_sample: str) -> str:
    """Load the prompt template and inject the CSV sample."""
    prompt_template = PROMPT_PATH.read_text(encoding="utf-8")

    if "{{table_text}}" in prompt_template:
        return prompt_template.replace("{{table_text}}", csv_sample)

    if "{{csv_sample}}" in prompt_template:
        return prompt_template.replace("{{csv_sample}}", csv_sample)

    raise ValueError(
        "The prompt template must contain {{table_text}} or {{csv_sample}}."
    )


def _clean_model_output(raw_content: str) -> str:
    """Remove accidental Markdown fences while preserving the CSV content."""
    content = raw_content.strip()

    if content.startswith("```"):
        lines = content.splitlines()
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines).strip()

    return content


def _parse_and_validate_metadata_csv(raw_content: str, source_columns: list[str]) -> pd.DataFrame:
    """Parse and strictly validate the CSV returned by the model."""
    cleaned_content = _clean_model_output(raw_content)

    try:
        metadata_df = pd.read_csv(
            StringIO(cleaned_content),
            dtype=str,
            keep_default_na=False,
        )
    except Exception as exc:
        raise ValueError("The model response is not valid CSV.") from exc

    if metadata_df.columns.tolist() != OUTPUT_COLUMNS:
        raise ValueError(
            "Unexpected output header. Expected exactly: "
            + ",".join(OUTPUT_COLUMNS)
        )

    if metadata_df["schemaName"].tolist() != source_columns:
        raise ValueError(
            "The schemaName values do not exactly match the source CSV columns "
            "or are not in the original order."
        )

    invalid_types = sorted(
        set(metadata_df["datatype"]) - ALLOWED_DATATYPES
    )
    if invalid_types:
        raise ValueError(
            "Unsupported datatype values returned by the model: "
            + ", ".join(invalid_types)
        )

    if len(metadata_df) != len(source_columns):
        raise ValueError(
            "The model must return exactly one metadata row per source column."
        )

    return metadata_df


def generate_metadata(reduced_csv_path: Path, output_path: Path, api_key: str, sample_rows: int = 20) -> None:
    """Generate column metadata and save it as a validated CSV file."""
    reduced_csv_path = Path(reduced_csv_path)
    output_path = Path(output_path)

    df = pd.read_csv(reduced_csv_path)
    csv_sample = df.head(sample_rows).to_csv(index=False)
    prompt = load_prompt(csv_sample)

    client = OpenAI(api_key=api_key)

    response = client.chat.completions.create(
        model="gpt-5.4-nano",
        messages=[
            {
                "role": "system",
                "content": (
                    "You extract metadata from tabular datasets. "
                    "Return only valid CSV with the exact requested header, "
                    "one row per input column, and no Markdown."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0,
    )

    raw_content = response.choices[0].message.content or ""
    metadata_df = _parse_and_validate_metadata_csv(
        raw_content=raw_content,
        source_columns=df.columns.astype(str).tolist(),
    )

    output_path.mkdir(parents=True, exist_ok=True)

    metadata_df.to_csv(output_path / Path(reduced_csv_path).name, index=False, encoding="utf-8")
