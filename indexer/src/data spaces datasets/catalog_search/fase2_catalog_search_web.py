"""
FASE 2 - Detector de catálogos públicos en Data Spaces
=======================================================
Ejecutar: python3 fase2_catalog_probe.py

Requiere:
    pip install requests beautifulsoup4 tqdm

Genera:
    fase2_resultados.csv  → todos los resultados con veredicto
    fase2_con_catalogo.csv → solo los que parecen tener catálogo visible
"""

import csv
import os
import time
import re
import sys
from urllib.parse import urlparse, urljoin

# Directorio donde está este script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

try:
    import requests
    from bs4 import BeautifulSoup
    from tqdm import tqdm
except ImportError:
    print("Instala dependencias: pip install requests beautifulsoup4 tqdm")
    sys.exit(1)

# ─────────────────────────────────────────────
# CONFIGURACIÓN
# ─────────────────────────────────────────────
INPUT_FILE   = os.path.join(SCRIPT_DIR, "fase1_candidatos.csv")
OUTPUT_ALL   = os.path.join(SCRIPT_DIR, "fase2_resultados.csv")
OUTPUT_HIT   = os.path.join(SCRIPT_DIR, "fase2_con_catalogo.csv")

TIMEOUT      = 10        # segundos por request
DELAY        = 1.2       # segundos entre requests (no saturar)
MAX_WORKERS  = 1         # secuencial por defecto (más seguro)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; DataSpaceCatalogBot/1.0; "
        "+https://your-org.example/bot)"
    ),
    "Accept-Language": "en,es;q=0.9",
}

# ─────────────────────────────────────────────
# PATRONES DE SUBDOMINIO / RUTA A PROBAR
# ─────────────────────────────────────────────
SUBDOMAINS = [
    "dataspace",
    "data",
    "catalog",
    "catalogue",
    "portal",
    "opendata",
    "datasets",
    "data-portal",
    "dataportal",
]

PATH_SUFFIXES = [
    "/catalog",
    "/catalogue",
    "/datasets",
    "/data",
    "/open-data",
    "/opendata",
    "/sparql",
    "/api/datasets",
    "/data-catalogue",
    "/search",
    "/browse",
    "/dataspace",
]

# ─────────────────────────────────────────────
# KEYWORDS QUE INDICAN CATÁLOGO EN EL HTML
# ─────────────────────────────────────────────
CATALOG_KEYWORDS = [
    "catalog", "catalogue", "datasets", "dataset",
    "open data", "opendata", "sparql", "ckan", "dcat",
    "browse data", "data portal", "dataportal",
    "search datasets", "download data", "data catalog",
    "data catalogue", "metadata", "api endpoint",
    "número de conjuntos", "conjuntos de datos",
    "catálogo", "catàleg", "conjunto de datos",
]

# Keywords muy específicas → alto peso
STRONG_KEYWORDS = [
    "ckan", "sparql", "dcat", "dataspace connector",
    "catálogo de datos", "data catalog", "data catalogue",
    "browse datasets", "search datasets",
]

# Plataformas conocidas en el <meta> o título
KNOWN_PLATFORMS = [
    "ckan", "dataverse", "socrata", "opendatasoft",
    "fiware", "gaia-x", "open data portal",
    "dataspace", "data space",
]


# ─────────────────────────────────────────────
# UTILIDADES
# ─────────────────────────────────────────────

def clean_url(url: str) -> str | None:
    """Limpia y normaliza la URL. Devuelve None si no es válida."""
    url = url.strip()
    # Tomar solo la primera si hay varias separadas por | o ,
    for sep in ["|", ",", " & ", " and "]:
        if sep in url:
            url = url.split(sep)[0].strip()
    if not url or url.lower() in ("n/a", "-", ""):
        return None
    if not url.startswith("http"):
        url = "https://" + url
    try:
        parsed = urlparse(url)
        if parsed.netloc:
            return url
    except Exception:
        pass
    return None


def get_base_domain(url: str) -> tuple[str, str]:
    """Devuelve (scheme, netloc_sin_www)."""
    parsed = urlparse(url)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower()
    netloc = re.sub(r"^www\.", "", netloc)
    return scheme, netloc


def probe_url(url: str, session: requests.Session) -> tuple[bool, int, str]:
    """
    Intenta acceder a una URL.
    Devuelve (éxito, status_code, url_final_tras_redirecciones).
    """
    try:
        resp = session.get(url, timeout=TIMEOUT, allow_redirects=True)
        final_url = resp.url
        ok = resp.status_code == 200 and len(resp.text) > 500
        return ok, resp.status_code, final_url
    except requests.exceptions.SSLError:
        try:
            resp = session.get(url.replace("https://", "http://"),
                               timeout=TIMEOUT, allow_redirects=True,
                               verify=False)
            return resp.status_code == 200 and len(resp.text) > 500, resp.status_code, resp.url
        except Exception:
            return False, 0, url
    except Exception:
        return False, 0, url


def analyze_html(html: str, url: str) -> dict:
    """
    Analiza el HTML de una página en busca de señales de catálogo.
    Devuelve un dict con score y evidencias.
    """
    soup = BeautifulSoup(html, "html.parser")
    text_lower = soup.get_text(separator=" ", strip=True).lower()
    title = soup.title.string.lower() if soup.title and soup.title.string else ""

    meta_tags = " ".join([
        m.get("content", "") for m in soup.find_all("meta")
    ]).lower()

    score = 0
    evidences = []

    # Título
    for kw in CATALOG_KEYWORDS:
        if kw in title:
            score += 4
            evidences.append(f"title: '{kw}'")
            break

    # Keywords fuertes en texto
    for kw in STRONG_KEYWORDS:
        if kw in text_lower:
            score += 3
            evidences.append(f"strong_kw: '{kw}'")

    # Keywords normales en texto
    hits = [kw for kw in CATALOG_KEYWORDS if kw in text_lower]
    score += min(len(hits) * 1, 5)
    if hits:
        evidences.append(f"text_kw: {hits[:4]}")

    # Plataformas conocidas
    for p in KNOWN_PLATFORMS:
        if p in text_lower or p in meta_tags:
            score += 4
            evidences.append(f"platform: '{p}'")
            break

    # Links internos con rutas de catálogo
    internal_links = [
        a.get("href", "").lower()
        for a in soup.find_all("a", href=True)
    ]
    for path in ["/catalog", "/datasets", "/sparql", "/data", "/catalogue"]:
        if any(path in lnk for lnk in internal_links):
            score += 3
            evidences.append(f"link: '{path}'")

    # Conteo de datasets mencionado numéricamente
    matches = re.findall(r'(\d[\d\.,]+)\s*(datasets?|conjuntos?|resources?)', text_lower)
    if matches:
        score += 3
        evidences.append(f"dataset_count: {matches[0]}")

    return {"html_score": score, "evidences": "; ".join(evidences[:6])}


def verdict(probe_hits: list[str], html_score: int, has_datasets: bool) -> str:
    """Calcula el veredicto final."""
    if has_datasets and (probe_hits or html_score >= 5):
        return "✅ MUY PROBABLE"
    if probe_hits and html_score >= 5:
        return "✅ MUY PROBABLE"
    if probe_hits or html_score >= 8:
        return "🟡 PROBABLE"
    if html_score >= 4:
        return "🟠 POSIBLE"
    return "❌ NO DETECTADO"


# ─────────────────────────────────────────────
# PIPELINE PRINCIPAL
# ─────────────────────────────────────────────

def process_entry(row: dict, session: requests.Session) -> dict:
    name      = row["name"]
    raw_web   = row["website"]
    meta_score = int(row["score"])
    has_ds    = bool(row.get("datasets", "").strip())

    result = {
        "rank":        row["rank"],
        "meta_score":  meta_score,
        "name":        name,
        "website":     raw_web,
        "access":      row.get("access", ""),
        "stage":       row.get("stage", ""),
        "status":      row.get("status", ""),
        "datasets":    row.get("datasets", ""),
        "probe_hits":  "",
        "html_score":  0,
        "html_evidences": "",
        "catalog_url": "",
        "verdict":     "❌ NO DETECTADO",
        "notes":       "",
    }

    base_url = clean_url(raw_web)
    if not base_url:
        result["notes"] = "URL inválida o ausente"
        result["verdict"] = "⚪ SIN URL"
        return result

    scheme, domain = get_base_domain(base_url)
    probe_hits = []

    # 1) Probar homepage original
    ok, status, final_url = probe_url(base_url, session)
    if not ok:
        result["notes"] = f"Homepage no responde (HTTP {status})"

    # 2) Probar subdominios alternativos
    for sub in SUBDOMAINS:
        candidate = f"{scheme}://{sub}.{domain}"
        ok_sub, st_sub, final_sub = probe_url(candidate, session)
        if ok_sub:
            probe_hits.append(final_sub)
        time.sleep(0.2)

    # 3) Probar rutas sobre la URL original
    parsed_base = urlparse(base_url)
    base_path_url = f"{parsed_base.scheme}://{parsed_base.netloc}"
    for path in PATH_SUFFIXES:
        candidate = base_path_url + path
        ok_path, st_path, final_path = probe_url(candidate, session)
        if ok_path:
            probe_hits.append(final_path)
        time.sleep(0.2)

    # 4) Analizar HTML de la homepage (si respondió)
    html_analysis = {"html_score": 0, "evidences": ""}
    try:
        resp = session.get(base_url, timeout=TIMEOUT, allow_redirects=True)
        if resp.status_code == 200 and len(resp.text) > 300:
            html_analysis = analyze_html(resp.text, base_url)
    except Exception as e:
        result["notes"] += f" | HTML error: {str(e)[:60]}"

    # 5) Si hubo probe_hits, analizar también el primero
    extra_html_score = 0
    if probe_hits:
        try:
            resp2 = session.get(probe_hits[0], timeout=TIMEOUT, allow_redirects=True)
            if resp2.status_code == 200:
                extra = analyze_html(resp2.text, probe_hits[0])
                extra_html_score = extra["html_score"]
                if extra_html_score > html_analysis["html_score"]:
                    html_analysis = extra
                    html_analysis["html_score"] = extra_html_score
        except Exception:
            pass

    result["probe_hits"]      = " | ".join(probe_hits[:5])
    result["html_score"]      = html_analysis["html_score"]
    result["html_evidences"]  = html_analysis.get("evidences", "")
    result["catalog_url"]     = probe_hits[0] if probe_hits else base_url
    result["verdict"]         = verdict(probe_hits, html_analysis["html_score"], has_ds)

    return result


def main():
    print("=" * 60)
    print("  FASE 2 - Detector de catálogos en Data Spaces")
    print("=" * 60)

    # Leer candidatos de fase 1
    try:
        with open(INPUT_FILE, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    except FileNotFoundError:
        print(f"❌ No se encuentra '{INPUT_FILE}'. Ponlo en la misma carpeta.")
        sys.exit(1)

    print(f"📋 {len(rows)} candidatos cargados desde {INPUT_FILE}")
    print(f"⏱  Tiempo estimado: ~{len(rows) * (DELAY + 2):.0f} segundos\n")

    session = requests.Session()
    session.headers.update(HEADERS)
    # Silenciar warnings de SSL
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    all_results = []

    for row in tqdm(rows, desc="Analizando", unit="espacio"):
        try:
            res = process_entry(row, session)
        except Exception as e:
            res = {**row, "verdict": "⚠️ ERROR", "notes": str(e)[:100]}
        all_results.append(res)
        time.sleep(DELAY)

    # Guardar todos
    fieldnames = [
        "rank", "meta_score", "name", "website", "access", "stage",
        "status", "datasets", "probe_hits", "html_score",
        "html_evidences", "catalog_url", "verdict", "notes"
    ]
    with open(OUTPUT_ALL, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_results)

    # Guardar solo los hits
    hits = [r for r in all_results if "PROBABLE" in r.get("verdict", "")]
    with open(OUTPUT_HIT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(hits)

    # Resumen
    print("\n" + "=" * 60)
    print("  RESUMEN FINAL")
    print("=" * 60)
    counts = {}
    for r in all_results:
        v = r.get("verdict", "?")
        counts[v] = counts.get(v, 0) + 1
    for v, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"  {v:<25} → {n:>3} espacios")
    print(f"\n✅ Con catálogo probable: {len(hits)} espacios")
    print(f"📄 Resultados completos : {OUTPUT_ALL}")
    print(f"📄 Solo candidatos hit  : {OUTPUT_HIT}")
    print("=" * 60)


if __name__ == "__main__":
    main()