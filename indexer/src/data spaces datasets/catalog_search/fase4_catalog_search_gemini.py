"""
FASE 4 - Búsqueda de catálogos con agente web (browser-use + Gemini)
=====================================================================
El agente abre un navegador real, navega por la web del espacio de datos
y decide por sí solo si tiene catálogo público y cuál es su URL.

Instalar dependencias:
    pip install browser-use langchain-google-genai python-dotenv

Instalar el navegador (solo la primera vez):
    playwright install chromium

Configurar API key de Gemini:
    Crear un fichero .env en la misma carpeta con:
        GEMINI_API_KEY=tu_clave_aqui

    La clave es GRATUITA en: https://aistudio.google.com/apikey
    (capa gratuita: 1.500 peticiones/día con gemini-2.0-flash)

Lee (en orden de prioridad):
    fase3_resultados.csv
    fase2_resultados.csv
    fase1_candidatos.csv

Genera:
    fase4_resultados.csv   → todos los espacios con veredicto actualizado
    fase4_catalogo_final.csv → solo los confirmados con catálogo
    fase4_resumen.txt      → resumen legible
"""

import asyncio
import csv
import os
import re
import sys
import time
import json
from datetime import datetime

# ─── Dependencias ───────────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
except ImportError:
    print("❌  Instala dependencias:")
    print("    pip install browser-use langchain-google-genai python-dotenv")
    sys.exit(1)

try:
    from langchain_google_genai import ChatGoogleGenerativeAI as _ChatGoogleGenerativeAI
    from browser_use import Agent
except ImportError:
    print("❌  Instala dependencias:")
    print("    pip install browser-use langchain-google-genai")
    sys.exit(1)


class ChatGoogleGenerativeAI(_ChatGoogleGenerativeAI):
    """Wrapper compatible con browser-use: añade 'provider', 'model_name' y permite setattr."""
    model_config = _ChatGoogleGenerativeAI.model_config.copy()
    model_config["extra"] = "allow"
    provider: str = "google"

    @property
    def model_name(self) -> str:
        return self.model

# ─── Configuración ──────────────────────────────────────────────────────────
load_dotenv()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Fichero de entrada (coge el más avanzado que exista)
for candidate in ["fase3_resultados.csv", "fase2_resultados.csv", "fase1_candidatos.csv"]:
    INPUT_FILE = os.path.join(SCRIPT_DIR, candidate)
    if os.path.exists(INPUT_FILE):
        break
else:
    print("❌  No se encontró ningún CSV de fases anteriores.")
    sys.exit(1)

OUTPUT_ALL     = os.path.join(SCRIPT_DIR, "fase4_resultados.csv")
OUTPUT_HIT     = os.path.join(SCRIPT_DIR, "fase4_catalogo_final.csv")
OUTPUT_SUMMARY = os.path.join(SCRIPT_DIR, "fase4_resumen.txt")

# Modelo Gemini a usar (gratuito con límite generoso)
GEMINI_MODEL = "gemini-2.0-flash"

# Pausa entre espacios de datos (segundos) para no saturar la API
DELAY_BETWEEN_SPACES = 5

# Tiempo máximo que el agente puede estar navegando por un espacio (segundos)
AGENT_TIMEOUT = 120

# Si True, solo procesa los espacios que en fases anteriores NO eran "MUY PROBABLE"
# útil para no repetir trabajo ya hecho
SKIP_ALREADY_CONFIRMED = True

# ─── Prompt del agente ──────────────────────────────────────────────────────
# Este es el texto que le enviamos al agente para que sepa qué buscar.
# Cuanto más claro y preciso sea, mejor funciona.

AGENT_TASK_TEMPLATE = """
Eres un investigador analizando espacios de datos europeos.

Tu tarea es determinar si el espacio de datos llamado "{name}" tiene un 
catálogo público de datasets accesible sin autenticación.

IMPORTANTE: Un "catálogo público" es una página web donde se listan los 
datasets disponibles con sus metadatos (título, descripción, formato, etc.).
Ejemplos de catálogos públicos: portales CKAN, Dataverse, SPARQL endpoints, 
páginas con listados de datasets descargables, etc.
NO cuenta como catálogo una simple página web corporativa aunque mencione datos.

Empieza visitando la web del proyecto: {website}

Pasos a seguir:
1. Visita la web del proyecto y examínala.
2. Busca enlaces o secciones que puedan llevar a un catálogo, portal de datos, 
   datasets, o similar. Prueba menús de navegación, pie de página, etc.
3. Si no encuentras nada, prueba añadiendo /catalog, /catalogue, /datasets o 
   /data a la URL base.
4. También prueba con subdominios como catalog., data., portal., o dataspace. 
   delante del dominio principal.
5. Si sigues sin encontrarlo, haz una búsqueda en Google o DuckDuckGo con:
   "{name}" catálogo datasets portal datos

Cuando termines, responde EXCLUSIVAMENTE con un JSON con este formato exacto 
(sin texto adicional, sin bloques de código markdown):
{{
  "has_catalog": true o false,
  "confidence": "HIGH", "MEDIUM" o "LOW",
  "catalog_url": "URL del catálogo si lo encontraste, o vacío si no",
  "platform": "tecnología del catálogo (CKAN, Dataverse, custom, etc.) o vacío",
  "datasets_count": número aproximado de datasets si lo ves, o 0,
  "notes": "breve explicación de lo que encontraste o por qué no hay catálogo"
}}
"""


# ─── Utilidades ─────────────────────────────────────────────────────────────

def clean_url(url: str) -> str | None:
    """Limpia y normaliza la URL."""
    if not url:
        return None
    url = url.strip()
    for sep in ["|", ",", " & "]:
        if sep in url:
            url = url.split(sep)[0].strip()
    if url.lower() in ("n/a", "-", ""):
        return None
    if not url.startswith("http"):
        url = "https://" + url
    return url


def parse_agent_response(response_text: str) -> dict:
    """
    Extrae el JSON de la respuesta del agente.
    El agente a veces añade texto extra antes/después del JSON.
    """
    default = {
        "has_catalog": False,
        "confidence": "LOW",
        "catalog_url": "",
        "platform": "",
        "datasets_count": 0,
        "notes": "No se pudo parsear la respuesta del agente",
    }

    if not response_text:
        return default

    # Intentar extraer JSON del texto (puede venir envuelto en markdown)
    # Buscar bloque ```json ... ```
    md_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", response_text, re.DOTALL)
    if md_match:
        json_str = md_match.group(1)
    else:
        # Buscar el primer { ... } en el texto
        brace_match = re.search(r"\{.*\}", response_text, re.DOTALL)
        if brace_match:
            json_str = brace_match.group(0)
        else:
            default["notes"] = f"Sin JSON en respuesta: {response_text[:200]}"
            return default

    try:
        parsed = json.loads(json_str)
        # Asegurar que tenga todas las claves
        for k, v in default.items():
            if k not in parsed:
                parsed[k] = v
        return parsed
    except json.JSONDecodeError as e:
        default["notes"] = f"JSON inválido: {e} | Raw: {json_str[:200]}"
        return default


def verdict_from_agent(agent_result: dict, previous_verdict: str = "") -> str:
    """Convierte el resultado del agente en un veredicto."""
    has_catalog  = agent_result.get("has_catalog", False)
    confidence   = agent_result.get("confidence", "LOW")
    catalog_url  = agent_result.get("catalog_url", "")

    already_strong = "MUY PROBABLE" in previous_verdict

    if has_catalog and confidence == "HIGH" and catalog_url:
        return "✅ MUY PROBABLE"
    if has_catalog and confidence in ("HIGH", "MEDIUM"):
        return "✅ MUY PROBABLE" if already_strong else "🟡 PROBABLE"
    if has_catalog and confidence == "LOW":
        return "🟠 POSIBLE"
    if already_strong:
        return "🟡 PROBABLE"  # El agente no lo confirmó, bajamos un poco
    return "❌ NO DETECTADO"


# ─── Agente principal ───────────────────────────────────────────────────────

async def run_agent_for_space(name: str, website: str, llm) -> dict:
    """
    Lanza el agente browser-use para un espacio de datos concreto.
    Devuelve el resultado parseado.
    """
    task = AGENT_TASK_TEMPLATE.format(name=name, website=website)

    agent = Agent(
        task=task,
        llm=llm,
        # Opciones de configuración del agente
        # max_actions_per_step limita cuántas acciones puede hacer por paso
        # para evitar bucles infinitos
    )

    try:
        result = await asyncio.wait_for(
            agent.run(),
            timeout=AGENT_TIMEOUT
        )
        # El agente devuelve un objeto con el resultado final
        # Intentamos extraer el texto de la respuesta final
        if hasattr(result, 'final_result'):
            response_text = result.final_result() or ""
        elif hasattr(result, '__str__'):
            response_text = str(result)
        else:
            response_text = ""

        return parse_agent_response(response_text)

    except asyncio.TimeoutError:
        return {
            "has_catalog": False,
            "confidence": "LOW",
            "catalog_url": "",
            "platform": "",
            "datasets_count": 0,
            "notes": f"Timeout: el agente superó los {AGENT_TIMEOUT}s",
        }
    except Exception as e:
        return {
            "has_catalog": False,
            "confidence": "LOW",
            "catalog_url": "",
            "platform": "",
            "datasets_count": 0,
            "notes": f"Error del agente: {str(e)[:200]}",
        }


# ─── Pipeline principal ──────────────────────────────────────────────────────

async def main():
    print("=" * 65)
    print("  FASE 4 - Búsqueda de catálogos con agente web + Gemini")
    print("=" * 65)

    # Verificar API key
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("\n❌  No se encontró GEMINI_API_KEY en el entorno.")
        print("    Crea un fichero .env con:")
        print("    GEMINI_API_KEY=tu_clave_aqui")
        print("    Obtén tu clave gratuita en: https://aistudio.google.com/apikey")
        sys.exit(1)

    # Inicializar el LLM
    print(f"\n🤖  Modelo: {GEMINI_MODEL}")
    llm = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=api_key,
        temperature=0.1,   # Bajo para respuestas más consistentes y estructuradas
    )

    # Leer fichero de entrada
    try:
        with open(INPUT_FILE, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        print(f"❌  No se encuentra '{INPUT_FILE}'")
        sys.exit(1)

    print(f"📋  {len(rows)} espacios cargados desde {os.path.basename(INPUT_FILE)}")

    # Filtrar los que ya están confirmados si se configuró así
    if SKIP_ALREADY_CONFIRMED:
        to_process = [r for r in rows if "MUY PROBABLE" not in r.get("verdict_final", r.get("verdict", ""))]
        skipped = len(rows) - len(to_process)
        if skipped > 0:
            print(f"⏭   Saltando {skipped} espacios ya marcados como MUY PROBABLE")
    else:
        to_process = rows

    print(f"🔍  Espacios a analizar: {len(to_process)}")
    est_min = len(to_process) * (AGENT_TIMEOUT / 2 + DELAY_BETWEEN_SPACES) / 60
    print(f"⏱   Tiempo estimado: ~{est_min:.0f} minutos (varía según la web de cada espacio)\n")

    all_results = []

    # Mapa de los ya confirmados para incluirlos en el output final sin reprocesar
    confirmed_by_name = {}
    if SKIP_ALREADY_CONFIRMED:
        for r in rows:
            if "MUY PROBABLE" in r.get("verdict_final", r.get("verdict", "")):
                confirmed_by_name[r.get("name", "")] = r

    for i, row in enumerate(to_process, 1):
        name    = row.get("name", "").strip()
        website = clean_url(row.get("website", ""))
        prev_verdict = row.get("verdict_final", row.get("verdict", ""))

        print(f"[{i:>3}/{len(to_process)}] {name[:55]:<55}", end=" ", flush=True)

        if not website:
            print("⚪  Sin URL")
            all_results.append({
                **row,
                "agent_has_catalog":   False,
                "agent_confidence":    "",
                "agent_catalog_url":   "",
                "agent_platform":      "",
                "agent_datasets_count": 0,
                "agent_notes":         "URL inválida o ausente",
                "verdict_fase4":       "⚪ SIN URL",
            })
            continue

        # Lanzar el agente
        agent_result = await run_agent_for_space(name, website, llm)
        verdict      = verdict_from_agent(agent_result, prev_verdict)

        emoji = "✅" if "MUY PROBABLE" in verdict else ("🟡" if "PROBABLE" in verdict else "❌")
        cat_url = agent_result.get("catalog_url", "")[:50] or "(no encontrado)"
        print(f"{emoji}  {verdict.split()[-1]:<12}  {cat_url}")

        all_results.append({
            # Campos originales
            "rank":              row.get("rank", ""),
            "meta_score":        row.get("meta_score", row.get("score", "")),
            "name":              name,
            "website":           website,
            "access":            row.get("access", ""),
            "stage":             row.get("stage", ""),
            "status":            row.get("status", ""),
            "datasets":          row.get("datasets", ""),
            # Veredictos de fases anteriores
            "fase2_verdict":     row.get("fase2_verdict", row.get("verdict", "")),
            "fase3_verdict":     row.get("verdict_final", ""),
            # Resultados del agente (fase 4)
            "agent_has_catalog":    agent_result.get("has_catalog", False),
            "agent_confidence":     agent_result.get("confidence", ""),
            "agent_catalog_url":    agent_result.get("catalog_url", ""),
            "agent_platform":       agent_result.get("platform", ""),
            "agent_datasets_count": agent_result.get("datasets_count", 0),
            "agent_notes":          agent_result.get("notes", ""),
            # Veredicto final fase 4
            "verdict_fase4":     verdict,
        })

        # Pausa entre espacios
        if i < len(to_process):
            time.sleep(DELAY_BETWEEN_SPACES)

    # Añadir los que se saltaron (ya confirmados)
    for name, row in confirmed_by_name.items():
        all_results.append({
            "rank":              row.get("rank", ""),
            "meta_score":        row.get("meta_score", row.get("score", "")),
            "name":              row.get("name", ""),
            "website":           row.get("website", ""),
            "access":            row.get("access", ""),
            "stage":             row.get("stage", ""),
            "status":            row.get("status", ""),
            "datasets":          row.get("datasets", ""),
            "fase2_verdict":     row.get("fase2_verdict", row.get("verdict", "")),
            "fase3_verdict":     row.get("verdict_final", ""),
            "agent_has_catalog":    True,
            "agent_confidence":     "HIGH",
            "agent_catalog_url":    row.get("ddg_catalog_url", row.get("catalog_url", "")),
            "agent_platform":       "",
            "agent_datasets_count": 0,
            "agent_notes":          "Confirmado en fases anteriores, no reprocesado",
            "verdict_fase4":        "✅ MUY PROBABLE",
        })

    # ─── Guardar resultados ──────────────────────────────────────────────────
    fieldnames = [
        "rank", "meta_score", "name", "website", "access", "stage", "status",
        "datasets", "fase2_verdict", "fase3_verdict",
        "agent_has_catalog", "agent_confidence", "agent_catalog_url",
        "agent_platform", "agent_datasets_count", "agent_notes",
        "verdict_fase4",
    ]

    with open(OUTPUT_ALL, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_results)

    hits = [r for r in all_results if "PROBABLE" in r.get("verdict_fase4", "")]
    with open(OUTPUT_HIT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(hits)

    # ─── Resumen ─────────────────────────────────────────────────────────────
    counts = {}
    for r in all_results:
        v = r["verdict_fase4"]
        counts[v] = counts.get(v, 0) + 1

    muy_probable = [r for r in all_results if "MUY PROBABLE" in r["verdict_fase4"]]
    probable     = [r for r in all_results if r["verdict_fase4"] == "🟡 PROBABLE"]

    lines = [
        "=" * 65,
        "  FASE 4 - RESUMEN FINAL (agente web + Gemini)",
        f"  Ejecutado: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "=" * 65,
        "",
        "DISTRIBUCIÓN DE VEREDICTOS:",
    ]
    for v, n in sorted(counts.items(), key=lambda x: -x[1]):
        lines.append(f"  {v:<30} → {n:>3} espacios")

    lines += ["", f"✅ CON CATÁLOGO MUY PROBABLE ({len(muy_probable)}):", "-" * 65]
    for r in muy_probable:
        url = r["agent_catalog_url"] or r["website"]
        plat = f"  [{r['agent_platform']}]" if r["agent_platform"] else ""
        lines.append(f"  {r['name'][:45]:<45} {url[:50]}{plat}")

    if probable:
        lines += ["", f"🟡 PROBABLE ({len(probable)}):", "-" * 65]
        for r in probable:
            url = r["agent_catalog_url"] or r["website"]
            lines.append(f"  {r['name'][:45]:<45} {url[:50]}")

    lines += [
        "",
        f"📄 Resultados completos : {OUTPUT_ALL}",
        f"📄 Solo hits            : {OUTPUT_HIT}",
        f"📄 Este resumen         : {OUTPUT_SUMMARY}",
        "=" * 65,
    ]

    summary = "\n".join(lines)
    print("\n" + summary)

    with open(OUTPUT_SUMMARY, "w", encoding="utf-8") as f:
        f.write(summary)


# ─── Punto de entrada ────────────────────────────────────────────────────────

if __name__ == "__main__":
    asyncio.run(main())