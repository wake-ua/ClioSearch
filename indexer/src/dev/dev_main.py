import os
import sys
import time
import traceback
import requests
import importlib

# ----------------------------------------
# CONFIG IMPORTADO
# ----------------------------------------
from shared.config import (
    DATA_DIR,
    QDRANT_URL,
    FC_QUERY_URL,
)

# ===============================================================
# Espera para servicios externos
# ===============================================================
def wait_for_http(url, retries=30, delay=3):
    """
    Espera a que un servicio HTTP esté respondiendo.
    Se considera OK cualquier código < 500.
    """
    for i in range(retries):
        try:
            print(f"[Esperando] Intento {i+1}/{retries} → {url}", flush=True)
            r = requests.get(url, timeout=5)
            if r.status_code < 500:
                print(f"[OK] Servicio disponible: {url}", flush=True)
                return
        except Exception as e:
            print(f"[NO DISPONIBLE] {url} → {e}", flush=True)

        time.sleep(delay)

    raise RuntimeError(f"No se pudo conectar al servicio: {url}")


# ===============================================================
# Etapa 1: dev_clean (recolecta metadata + samples)
# ===============================================================
def run_clean():
    print("\n=== [1/2] Ejecutando dev_clean.main() ===", flush=True)

    try:
        mod = importlib.import_module("dev.dev_clean")
        if hasattr(mod, "main"):
            mod.main()
        else:
            print("dev_clean no define main(); solo importando módulo.")
        print("[OK] dev_clean completado.\n", flush=True)
    except Exception:
        print("[ERROR] dev_clean falló", flush=True)
        traceback.print_exc()
        sys.exit(1)


# ===============================================================
# Etapa 2: dev_index (indexa metadata + samples a Qdrant)
# ===============================================================
def run_index():
    print("\n=== [2/2] Ejecutando dev_index.main() ===", flush=True)

    try:
        mod = importlib.import_module("dev.dev_index")
        if hasattr(mod, "main"):
            mod.main()
        else:
            print("dev_index no define main(); solo importando módulo.")

        print("[OK] dev_index completado.\n", flush=True)

    except SystemExit as e:
        code = int(e.code) if isinstance(e.code, int) else 1
        if code != 0:
            print(f"dev_index terminó con SystemExit código {code}", flush=True)
            sys.exit(code)
        print("dev_index completado (SystemExit 0)", flush=True)

    except Exception:
        print("[ERROR] dev_index falló", flush=True)
        traceback.print_exc()
        sys.exit(1)


# ===============================================================
# MAIN PIPELINE
# ===============================================================
def main():
    print("=== INICIANDO INDEXADOR (clean + index) ===", flush=True)

    # Crear DATA_DIR si no existe
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    print("\n=== Esperando servicios críticos ===", flush=True)

    # Qdrant
    wait_for_http(f"{QDRANT_URL}/collections")

    # Federated Catalog
    wait_for_http(FC_QUERY_URL)

    print("[Extra] Esperando 10 segundos adicionales...\n", flush=True)
    time.sleep(10)

    print("=== Todos los servicios disponibles ===\n", flush=True)

    # Ejecutar pipeline
    run_clean()
    run_index()

    print("\n=== PROCESO COMPLETO ===", flush=True)
    sys.exit(0)


if __name__ == "__main__":
    main()
