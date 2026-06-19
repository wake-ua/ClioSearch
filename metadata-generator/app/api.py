import base64
import logging
import os
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from services.csv_sampler import create_reduced_csv
from services.metadata_generator import generate_metadata

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

load_dotenv(Path(__file__).resolve().parent / ".env")

MAX_FILE_SIZE = 1 * 1024 * 1024  # 1 MB

app = FastAPI(title="Metadata Generator API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    tb = traceback.format_exc()
    logger.error(f"Unhandled exception:\n{tb}")
    return JSONResponse(status_code=500, content={"detail": tb})


@app.post("/generate")
async def generate(file: UploadFile = File(...)):
    # Validar extensión
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted.")

    content = await file.read()

    # Validar tamaño (1 MB)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds the 1 MB limit.")

    # Validar API key
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY is not configured.")

    # Trabajamos en un directorio temporal — nada se guarda en disco de forma permanente
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        # Guardar el CSV subido temporalmente
        stem = Path(file.filename).stem
        input_path = tmpdir / file.filename
        input_path.write_bytes(content)

        # 1. Generar sample
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        sample_filename = f"{stem}_sample_{timestamp}.csv"
        sample_path = tmpdir / sample_filename
        try:
            create_reduced_csv(
                input_path=input_path,
                output_path=sample_path,
                max_rows=20,
                method="random",
            )
        except Exception as exc:
            logger.exception("Sample generation failed")
            raise HTTPException(status_code=500, detail=f"Sample generation failed: {traceback.format_exc()}")

        # 2. Generar metadatos (diccionario de datos)
        metadata_dir = tmpdir / "metadata"
        try:
            generate_metadata(
                reduced_csv_path=sample_path,
                output_path=metadata_dir,
                sample_rows=20,
                api_key=api_key,
            )
        except Exception as exc:
            logger.exception("Metadata generation failed")
            raise HTTPException(status_code=500, detail=f"Metadata generation failed: {traceback.format_exc()}")

        # generate_metadata guarda el archivo con el mismo nombre que el sample
        metadata_path = metadata_dir / sample_filename

        # Leer ambos archivos antes de que el tmpdir se borre
        sample_bytes = sample_path.read_bytes()
        metadata_bytes = metadata_path.read_bytes()

    return JSONResponse({
        "sample": {
            "filename": sample_filename,
            "content": base64.b64encode(sample_bytes).decode(),
        },
        "dictionary": {
            "filename": f"{stem}_dictionary_{timestamp}.csv",
            "content": base64.b64encode(metadata_bytes).decode(),
        },
    })


@app.get("/health")
def health():
    return {"status": "ok"}