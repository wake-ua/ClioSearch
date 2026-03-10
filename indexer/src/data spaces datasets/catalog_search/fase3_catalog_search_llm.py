"""
FASE 3 - Búsqueda web de catálogos con DuckDuckGo (sin API key)
================================================================
Ejecutar: python3 fase3_search.py

Requiere:
    pip install duckduckgo-search requests beautifulsoup4 tqdm

Lee:
    fase2_resultados.csv   (generado por fase2_catalog_probe.py)
    Si no existe, puede leer fase1_candidatos.csv directamente.

Genera:
    fase3_resultados.csv   → todos los 80 con veredicto actualizado
    fase3_catalogo_final.csv → solo los que tienen catálogo visible
    fase3_resumen.txt      → resumen legible
"""

import csv
import os
import re
import sys
import time
import random

try:
    from duckduckgo_search import DDGS
    import requests
    from bs4 import BeautifulSoup
    from tqdm import tqdm
except ImportError:
    print("Instala dependencias:")
    print("  pip install duckduckgo-search requests beautifulsoup4 tqdm")
    sys.exit(1)

# ─────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

# Lee fase2 si existe, si no fase1
INPUT_FILE  = os.path.join(SCRIPT_DIR, "fase2_resultados.csv")
if not os.path.exists(INPUT_FILE):
    INPUT_FILE = os.path.join(SCRIPT_DIR, "fase1_candidatos.csv")
    print(f"⚠️  fase2_resultados.csv no encontrado, usando fase1_candidatos.csv")

OUTPUT_ALL     = os.path.join(SCRIPT_DIR, "fase3_resultados.csv")
OUTPUT_HIT     = os.path.join(SCRIPT_DIR, "fase3_catalogo_final.csv")
OUTPUT_SUMMARY = os.path.join(SCRIPT_DIR, "fase3_resumen.txt")

# Pausa entre búsquedas (DDG limita si vas muy rápido)
DELAY_MIN = 2.5
DELAY_MAX = 5.0

TIMEOUT = 10

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    )
}

# ─────────────────────────────────────────────
# KEYWORDS QUE INDICAN URL DE CATÁLOGO
# ─────────────────────────────────────────────

# Palabras en la URL que sugieren catálogo
CATALOG_URL_KEYWORDS = [
    "catalog", "catalogue", "dataspace", "data-space",
    "datasets", "portal", "opendata", "open-data",
    "dataportal", "data-portal", "sparql", "ckan",
    "browse", "search", "repository", "registry",
]

# Palabras en el título/snippet del resultado que sugieren catálogo
CATALOG_SNIPPET_KEYWORDS = [
    "catalog", "catalogue", "datasets", "open data",
    "data portal", "dataportal", "sparql endpoint",
    "ckan", "dataverse", "data space", "dataspace",
    "conjuntos de datos", "catálogo", "browse data",
    "metadata", "data registry", "data repository",
]

# Plataformas de catálogo conocidas (detección por URL o snippet)
KNOWN_CATALOG_PLATFORMS = [
    "ckan.org", "dataverse", "socrata", "opendatasoft",
    "data.europa.eu", "data.gov", "data.world",
    "huggingface.co/datasets", "zenodo.org",
]

# ─────────────────────────────────────────────
# QUERIES DDG A LANZAR POR ESPACIO
# ─────────────────────────────────────────────
def build_queries(name: str, description: str = "", website: str = "") -> list[str]:
    """Genera 3 queries de búsqueda distintas para un espacio."""
    # Limpiar nombre (quitar variantes con |)
    clean_name = name.split("|")[0].strip()
    # Quitar palabras demasiado genéricas si el nombre es largo
    if len(clean_name) > 60:
        clean_name = clean_name[:60]

    queries = [
        f'"{clean_name}" dataspace catalog datasets',
        f'"{clean_name}" open data portal catalogue',
        f'"{clean_name}" data space public datasets browse',
    ]

    # Si hay dominio conocido, añadir una query más específica
    if website:
        domain = re.sub(r'https?://(www\.)?', '', website).split('/')[0].split('|')[0].strip()
        if domain and '.' in domain:
            queries.append(f'site:{domain} OR "{clean_name}" catalog datasets')

    return queries[:3]  # Máximo 3 por espacio


# ─────────────────────────────────────────────
# EVALUACIÓN DE RESULTADOS DDG
# ─────────────────────────────────────────────
def score_ddg_result(result: dict) -> tuple[int, list[str]]:
    """
    Evalúa un resultado DDG individual.
    Devuelve (score, evidencias).
    """
    score = 0
    evidences = []

    url   = (result.get("href") or result.get("url") or "").lower()
    title = (result.get("title") or "").lower()
    body  = (result.get("body") or result.get("snippet") or "").lower()
    text  = title + " " + body

    # URL con keywords de catálogo
    url_hits = [kw for kw in CATALOG_URL_KEYWORDS if kw in url]
    if url_hits:
        score += len(url_hits) * 2
        evidences.append(f"url_kw: {url_hits[:3]}")

    # Plataformas conocidas en URL
    for platform in KNOWN_CATALOG_PLATFORMS:
        if platform in url:
            score += 5
            evidences.append(f"platform: {platform}")
            break

    # Keywords en título/snippet
    snippet_hits = [kw for kw in CATALOG_SNIPPET_KEYWORDS if kw in text]
    if snippet_hits:
        score += len(snippet_hits)
        evidences.append(f"text_kw: {snippet_hits[:3]}")

    # Título muy sugerente
    strong_title = any(t in title for t in [
        "catalog", "catalogue", "data portal", "open data",
        "datasets", "catálogo", "dataspace"
    ])
    if strong_title:
        score += 3
        evidences.append("strong_title")

    return score, evidences


def analyze_ddg_results(results: list[dict], original_website: str) -> dict:
    """
    Analiza todos los resultados DDG para un espacio.
    Devuelve el mejor candidato a URL de catálogo + score.
    """
    if not results:
        return {"ddg_score": 0, "ddg_catalog_url": "", "ddg_evidences": "no results"}

    scored = []
    for r in results:
        s, ev = score_ddg_result(r)
        url = r.get("href") or r.get("url") or ""
        scored.append((s, url, ev, r.get("title", "")))

    scored.sort(key=lambda x: -x[0])
    best_score, best_url, best_ev, best_title = scored[0]

    # Penalizar si la mejor URL es la misma web original (no es un catálogo nuevo)
    if original_website:
        orig_domain = re.sub(r'https?://(www\.)?', '', original_website).split('/')[0]
        best_domain = re.sub(r'https?://(www\.)?', '', best_url).split('/')[0]
        if orig_domain and orig_domain in best_domain and not any(
            kw in best_url.lower() for kw in CATALOG_URL_KEYWORDS
        ):
            best_score = max(0, best_score - 3)

    return {
        "ddg_score":       best_score,
        "ddg_catalog_url": best_url,
        "ddg_evidences":   "; ".join(best_ev[:4]),
        "ddg_title":       best_title,
    }


# ─────────────────────────────────────────────
# VERIFICACIÓN OPCIONAL DE URL ENCONTRADA
# ─────────────────────────────────────────────
def verify_url(url: str, session: requests.Session) -> bool:
    """Comprueba rápido que la URL responde y tiene contenido."""
    if not url or not url.startswith("http"):
        return False
    try:
        r = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        return r.status_code == 200 and len(r.text) > 500
    except Exception:
        return False


# ─────────────────────────────────────────────
# VEREDICTO FINAL COMBINADO (fase2 + fase3)
# ─────────────────────────────────────────────
def final_verdict(
    fase2_verdict: str,
    ddg_score: int,
    ddg_url: str,
    has_datasets: bool,
    url_verified: bool
) -> str:
    already_strong = "MUY PROBABLE" in fase2_verdict or "PROBABLE" in fase2_verdict

    if has_datasets and (already_strong or ddg_score >= 5):
        return "✅ MUY PROBABLE"
    if already_strong and ddg_score >= 3:
        return "✅ MUY PROBABLE"
    if already_strong or (ddg_score >= 6 and url_verified):
        return "✅ MUY PROBABLE"
    if ddg_score >= 4 or already_strong:
        return "🟡 PROBABLE"
    if ddg_score >= 2:
        return "🟠 POSIBLE"
    return "❌ NO DETECTADO"


# ─────────────────────────────────────────────
# PIPELINE PRINCIPAL
# ─────────────────────────────────────────────
def main():
    print("=" * 60)
    print("  FASE 3 - Búsqueda DDG de catálogos en Data Spaces")
    print("=" * 60)

    # Leer input
    try:
        with open(INPUT_FILE, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        print(f"❌ No se encuentra '{INPUT_FILE}'")
        sys.exit(1)

    print(f"📋 {len(rows)} espacios cargados desde {os.path.basename(INPUT_FILE)}")
    est = len(rows) * ((DELAY_MIN + DELAY_MAX) / 2) * 3  # 3 queries por espacio
    print(f"⏱  Tiempo estimado: ~{est/60:.1f} minutos\n")

    session = requests.Session()
    session.headers.update(HEADERS)

    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    all_results = []

    with DDGS() as ddgs:
        for row in tqdm(rows, desc="Buscando en DDG", unit="espacio"):
            name        = row.get("name", "").strip()
            website     = row.get("website", "").strip()
            description = row.get("reasons", "") or row.get("description", "")
            has_datasets = bool(row.get("datasets", "").strip())
            fase2_v     = row.get("verdict", "")

            queries = build_queries(name, description, website)

            all_ddg_results = []
            for q in queries:
                try:
                    results = list(ddgs.text(q, max_results=5))
                    all_ddg_results.extend(results)
                except Exception as e:
                    tqdm.write(f"  ⚠️  DDG error en '{name}': {e}")
                # Pausa aleatoria entre queries del mismo espacio
                time.sleep(random.uniform(1.0, 2.0))

            analysis = analyze_ddg_results(all_ddg_results, website)

            # Verificar URL encontrada (solo si score prometedor)
            url_verified = False
            if analysis["ddg_score"] >= 4 and analysis["ddg_catalog_url"]:
                url_verified = verify_url(analysis["ddg_catalog_url"], session)

            verdict = final_verdict(
                fase2_v,
                analysis["ddg_score"],
                analysis["ddg_catalog_url"],
                has_datasets,
                url_verified,
            )

            all_results.append({
                # Campos originales
                "rank":             row.get("rank", ""),
                "meta_score":       row.get("meta_score", row.get("score", "")),
                "name":             name,
                "website":          website,
                "access":           row.get("access", ""),
                "stage":            row.get("stage", ""),
                "status":           row.get("status", ""),
                "datasets":         row.get("datasets", ""),
                # Fase 2 (si existe)
                "fase2_verdict":    fase2_v,
                "fase2_probe_hits": row.get("probe_hits", ""),
                "fase2_html_score": row.get("html_score", ""),
                # Fase 3
                "ddg_score":        analysis["ddg_score"],
                "ddg_catalog_url":  analysis["ddg_catalog_url"],
                "ddg_title":        analysis.get("ddg_title", ""),
                "ddg_evidences":    analysis["ddg_evidences"],
                "url_verified":     "✅" if url_verified else "",
                # Veredicto final
                "verdict_final":    verdict,
            })

            # Pausa entre espacios
            time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

    # ─── Guardar resultados ───────────────────
    fieldnames = [
        "rank", "meta_score", "name", "website", "access", "stage", "status",
        "datasets", "fase2_verdict", "fase2_probe_hits", "fase2_html_score",
        "ddg_score", "ddg_catalog_url", "ddg_title", "ddg_evidences",
        "url_verified", "verdict_final",
    ]

    with open(OUTPUT_ALL, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_results)

    hits = [r for r in all_results if "PROBABLE" in r["verdict_final"]]
    with open(OUTPUT_HIT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(hits)

    # ─── Resumen ─────────────────────────────
    counts = {}
    for r in all_results:
        v = r["verdict_final"]
        counts[v] = counts.get(v, 0) + 1

    muy_probable = [r for r in all_results if "MUY PROBABLE" in r["verdict_final"]]
    probable     = [r for r in all_results if r["verdict_final"] == "🟡 PROBABLE"]

    summary_lines = [
        "=" * 60,
        "  FASE 3 - RESUMEN FINAL",
        "=" * 60,
        "",
        "DISTRIBUCIÓN DE VEREDICTOS:",
    ]
    for v, n in sorted(counts.items(), key=lambda x: -x[1]):
        summary_lines.append(f"  {v:<28} → {n:>3} espacios")

    summary_lines += [
        "",
        f"✅ CON CATÁLOGO MUY PROBABLE ({len(muy_probable)}):",
        "-" * 60,
    ]
    for r in muy_probable:
        url = r["ddg_catalog_url"] or r["website"]
        summary_lines.append(f"  {r['name'][:45]:<45} {url[:55]}")

    summary_lines += [
        "",
        f"🟡 PROBABLE ({len(probable)}):",
        "-" * 60,
    ]
    for r in probable:
        url = r["ddg_catalog_url"] or r["website"]
        summary_lines.append(f"  {r['name'][:45]:<45} {url[:55]}")

    summary_lines += [
        "",
        f"📄 Resultados completos : {OUTPUT_ALL}",
        f"📄 Solo hits            : {OUTPUT_HIT}",
        f"📄 Este resumen         : {OUTPUT_SUMMARY}",
        "=" * 60,
    ]

    summary_text = "\n".join(summary_lines)
    print("\n" + summary_text)

    with open(OUTPUT_SUMMARY, "w", encoding="utf-8") as f:
        f.write(summary_text)


if __name__ == "__main__":
    main()
