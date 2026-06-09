import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from services.csv_sampler import create_reduced_csv
from services.metadata_generator import generate_metadata


load_dotenv(Path(__file__).resolve().parent / ".env")


def build_sample_output_path(input_csv: Path, output_dir: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return output_dir / f"{input_csv.stem}_sample_{timestamp}.csv"


def validate_input_csv(input_csv: Path) -> None:
    if not input_csv.exists():
        raise FileNotFoundError(f"El archivo de entrada no existe: {input_csv}")

    if not input_csv.is_file():
        raise ValueError(f"La ruta de entrada no es un archivo: {input_csv}")

    if input_csv.suffix.lower() != ".csv":
        raise ValueError("El archivo de entrada debe tener extensión .csv")


def validate_sample_csv(input_csv: Path) -> None:
    """Comprueba que el CSV de entrada parece un sample generado."""
    if "_sample_" not in input_csv.stem:
        raise ValueError(
            "El modo 'metadata' requiere un CSV de sample. "
            "Genera primero el sample con --mode sample o usa --mode both."
        )


def run_sample_generation(input_csv: Path, output_dir: Path, max_rows: int, method: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    sample_path = build_sample_output_path(input_csv, output_dir)

    print("\n--- Generación del sample ---")
    print(f"CSV de entrada: {input_csv}")
    print(f"CSV de salida:  {sample_path}")
    print(f"Método:         {method}")
    print(f"Máximo de filas: {max_rows}")

    create_reduced_csv(
        input_path=input_csv,
        output_path=sample_path,
        max_rows=max_rows,
        method=method,
    )

    print(f"Sample generado correctamente: {sample_path}")
    return sample_path


def run_metadata_generation(input_csv: Path, output_dir: Path, sample_rows: int, api_key: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\n--- Generación de metadatos ---")
    print(f"CSV usado:       {input_csv}")
    print(f"Directorio salida: {output_dir}")

    generate_metadata(
        reduced_csv_path=input_csv,
        output_path=output_dir,
        sample_rows=sample_rows,
        api_key=api_key,
    )

    print(f"Metadatos generados correctamente en: {output_dir}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Genera un sample de un CSV, sus metadatos o ambas cosas. "
            "Por defecto ejecuta ambos procesos."
        )
    )

    parser.add_argument(
        "input_csv",
        type=Path,
        help="Ruta al archivo CSV de entrada.",
    )
    parser.add_argument(
        "--mode",
        choices=["sample", "metadata", "both"],
        default="both",
        help=(
            "Proceso que se ejecutará: sample, metadata o both "
            "(por defecto: both)."
        ),
    )
    parser.add_argument(
        "--sample-output-dir",
        type=Path,
        default=Path("samples"),
        help="Directorio donde se guardará el sample (por defecto: samples).",
    )
    parser.add_argument(
        "--metadata-output-dir",
        type=Path,
        default=Path("metadata"),
        help=(
            "Directorio donde se guardarán los metadatos "
            "(por defecto: metadata)."
        ),
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=20,
        help="Número máximo de filas del sample (por defecto: 20).",
    )
    parser.add_argument(
        "--method",
        choices=["first_rows", "random", "cluster"],
        default="random",
        help="Método de muestreo (por defecto: random).",
    )
    parser.add_argument(
        "--sample-rows",
        type=int,
        default=20,
        help=(
            "Número de filas que se enviarán al modelo para generar "
            "los metadatos (por defecto: 20)."
        ),
    )

    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        validate_input_csv(args.input_csv)

        if args.max_rows < 1:
            raise ValueError("--max-rows debe ser mayor que cero")

        if args.sample_rows < 1:
            raise ValueError("--sample-rows debe ser mayor que cero")

        if args.mode == "metadata":
            validate_sample_csv(args.input_csv)

        api_key: str | None = None
        if args.mode in {"metadata", "both"}:
            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise RuntimeError(
                    "OPENAI_API_KEY no está definida en el entorno ni en el archivo .env"
                )

        metadata_input = args.input_csv

        if args.mode in {"sample", "both"}:
            metadata_input = run_sample_generation(
                input_csv=args.input_csv,
                output_dir=args.sample_output_dir,
                max_rows=args.max_rows,
                method=args.method,
            )

        if args.mode in {"metadata", "both"}:
            run_metadata_generation(
                input_csv=metadata_input,
                output_dir=args.metadata_output_dir,
                sample_rows=args.sample_rows,
                api_key=api_key,
            )

    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print("\nProceso finalizado correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
