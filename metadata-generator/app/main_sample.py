from pathlib import Path
import argparse
from datetime import datetime

from services.csv_sampler import create_reduced_csv


def build_sample_output_path(input_csv: Path, output_dir: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = input_csv.stem

    return output_dir / f"{stem}_sample_{timestamp}.csv"


def run_sample_generation(
    input_csv: Path,
    output_dir: Path,
    max_rows: int = 20,
    method: str = "random",
) -> Path:
    if not input_csv.exists():
        raise FileNotFoundError(f"Input file does not exist: {input_csv}")

    if input_csv.suffix.lower() != ".csv":
        raise ValueError("Input file must be a CSV file")

    output_dir.mkdir(parents=True, exist_ok=True)

    sample_path = build_sample_output_path(input_csv, output_dir)

    print(f"Input CSV: {input_csv}")
    print(f"Output sample: {sample_path}")
    print(f"Method: {method}")
    print(f"Max rows: {max_rows}")

    create_reduced_csv(
        input_path=input_csv,
        output_path=sample_path,
        max_rows=max_rows,
        method=method,
    )

    print("\nSample generated successfully.")
    print(f"Sample CSV: {sample_path}")

    return sample_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate only a reduced CSV sample from an input CSV."
    )

    parser.add_argument(
        "input_csv",
        type=str,
        help="Path to the input CSV file.",
    )

    parser.add_argument(
        "--output-dir",
        type=str,
        default="outputs",
        help="Directory where the sample CSV will be saved.",
    )

    parser.add_argument(
        "--max-rows",
        type=int,
        default=20,
        help="Maximum number of rows for the reduced CSV sample.",
    )

    parser.add_argument(
        "--method",
        type=str,
        default="random",
        choices=["first_rows", "random", "cluster"],
        help="Sampling method to use.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    try:
        run_sample_generation(
            input_csv=Path(args.input_csv),
            output_dir=Path(args.output_dir),
            max_rows=args.max_rows,
            method=args.method,
        )

    except Exception as exc:
        print("\nSample generation failed.")
        print(f"Error: {exc}")
        raise


if __name__ == "__main__":
    main()