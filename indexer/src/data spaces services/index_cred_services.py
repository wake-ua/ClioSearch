"""
Scraper de soluciones del CRED (https://cred.digital.gob.es/soluciones)
Extrae: nombre, entidad, sector, categoria, descripcion, propuesta_de_valor,
        sobre_la_entidad, url_detalle, url_herramienta

Incluye normalización automática de la columna `sector` mediante embeddings
semánticos (sentence-transformers) + clustering DBSCAN, sin necesidad de
definir manualmente ningún mapeo.

Requisitos:
    pip install requests beautifulsoup4 sentence-transformers scikit-learn numpy

Uso:
    python index_cred_services.py
    → genera: soluciones_cred.csv
"""

import csv
import time
import numpy as np
import requests
from bs4 import BeautifulSoup
from collections import Counter

BASE_URL = "https://cred.digital.gob.es"

CATEGORIAS = [
    ("Building blocks de espacios de datos",  "/soluciones/building-blocks-de-espacios-de-datos"),
    ("Descubrimiento de datos",               "/soluciones/descubrimiento-de-datos"),
    ("Herramientas de tratamiento de datos",  "/soluciones/herramientas-de-tratamiento-de-datos"),
    ("Cumplimiento normativo",                "/soluciones/herramientas-para-asegurar-el-cumplimiento"),
    ("Plataformas de espacios de datos",      "/soluciones/plataformas-de-espacios-de-datos"),
    ("Productos y servicios de datos",        "/soluciones/productos-y-servicios-de-datos"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    )
}


# ── Scraping ─────────────────────────────────────────────────────────────────

def get_soup(url: str) -> BeautifulSoup:
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def get_detail_urls(cat_url: str) -> list[dict]:
    """Devuelve lista de {url_detalle, nombre, descripcion_corta} de una categoría."""
    soup = get_soup(BASE_URL + cat_url)
    results = []

    for article in soup.select("article.dnt-card-generic"):
        nombre_tag = article.select_one("div.dnt-date p")
        nombre = nombre_tag.get_text(strip=True) if nombre_tag else ""

        desc_corta = ""
        sector_previo = ""
        text_div = article.select_one("div.dnt-text")
        if text_div:
            paras = text_div.find_all("p")
            for p in paras:
                b = p.find("b")
                if b:
                    sector_previo = b.get_text(strip=True)
                else:
                    if not desc_corta:
                        desc_corta = p.get_text(strip=True)

        btn = article.select_one("a.dnt-cmp-btn")
        href = btn.get("href", "") if btn else ""
        if href and not href.startswith("http"):
            href = BASE_URL + href

        if href:
            results.append({
                "url_detalle": href,
                "nombre_previo": nombre,
                "descripcion_previa": desc_corta,
                "sector_previo": sector_previo,
            })

    return results


def parse_detail(url: str) -> dict:
    """Extrae todos los campos de una página de detalle."""
    soup = get_soup(url)
    data = {
        "nombre": "",
        "entidad": "",
        "sector": "",
        "descripcion": "",
        "propuesta_de_valor": "",
        "sobre_la_entidad": "",
        "url_herramienta": "",
    }

    h1 = soup.find("h1", class_="cmp-title__text")
    if h1:
        data["nombre"] = h1.get_text(strip=True)

    col3 = soup.select_one("div.col-lg-3")
    if col3:
        b = col3.find("b")
        if b:
            data["sector"] = b.get_text(strip=True)

    for a in soup.find_all("a", class_="dnt-cmp-btn"):
        if "Página web" in a.get_text():
            data["url_herramienta"] = a.get("href", "")
            break

    col9 = soup.select_one("div.col-lg-9")
    if not col9:
        return data

    bloques = col9.select("div.cmp-text")
    state = "entidad"
    for bloque in bloques:
        clases = bloque.get("class", [])
        texto = bloque.get_text(strip=True)
        if not texto:
            continue

        if state == "entidad":
            if "dnt-txt-title-100" in clases:
                data["entidad"] = texto
                state = "descripcion"

        elif state == "descripcion":
            if "dnt-title-default" in clases:
                p = bloque.find("p")
                data["descripcion"] = p.get_text(strip=True) if p else texto
                state = "propuesta_header"

        elif state == "propuesta_header":
            if "dnt-txt-title-100" in clases:
                state = "propuesta"

        elif state == "propuesta":
            if "dnt-title-default" in clases:
                items = [li.get_text(strip=True) for li in bloque.find_all("li")]
                data["propuesta_de_valor"] = " | ".join(items) if items else texto
                state = "sobre_header"

        elif state == "sobre_header":
            if "dnt-txt-title-100" in clases:
                state = "sobre"

        elif state == "sobre":
            if "dnt-title-default" in clases:
                data["sobre_la_entidad"] = texto
                break

    return data


def scrape_all() -> list[dict]:
    rows = []
    for categoria, cat_path in CATEGORIAS:
        print(f"\n📂 Categoría: {categoria}")
        detail_links = get_detail_urls(cat_path)
        print(f"   → {len(detail_links)} soluciones encontradas")

        for item in detail_links:
            url = item["url_detalle"]
            print(f"   Scraping: {url}")
            try:
                detail = parse_detail(url)
                detail["categoria"] = categoria
                detail["url_detalle"] = url
                if not detail["nombre"]:
                    detail["nombre"] = item.get("nombre_previo", "")
                if not detail["sector"]:
                    detail["sector"] = item.get("sector_previo", "")
                rows.append(detail)
            except Exception as e:
                print(f"   ⚠️  Error en {url}: {e}")
                rows.append({
                    "nombre": item.get("nombre_previo", ""),
                    "entidad": "",
                    "sector": item.get("sector_previo", ""),
                    "descripcion": item.get("descripcion_previa", ""),
                    "propuesta_de_valor": "",
                    "sobre_la_entidad": "",
                    "url_herramienta": "",
                    "categoria": categoria,
                    "url_detalle": url,
                })
            time.sleep(0.5)

    return rows


# ── Normalización semántica de sectores ──────────────────────────────────────

def build_sector_mapping(sectores_raw: list[str], eps: float = 0.18) -> dict[str, str]:
    """
    Recibe todos los valores brutos de sector (con repeticiones),
    y devuelve un diccionario {valor_bruto: valor_canónico}.

    Estrategia:
      1. Normalizar a Title Case para comparación.
      2. Generar embeddings con un modelo multilingüe ligero.
      3. Agrupar con DBSCAN (similitud coseno). Cada cluster representa
         un concepto real; los outliers (label=-1) se dejan como están.
      4. Dentro de cada cluster, el valor canónico es el más frecuente
         (o el más largo si hay empate, para preferir la forma completa).

    Parámetro eps: umbral de distancia coseno. 0.18 ≈ similitud >0.82.
    Súbelo (ej. 0.25) si quieres fusionar conceptos más distintos;
    bájalo si quieres ser más estricto.
    """
    from sentence_transformers import SentenceTransformer
    from sklearn.cluster import DBSCAN

    # Valores únicos (normalizados a Title Case para el embedding)
    unique_raw = list(set(sectores_raw))
    unique_normalized = [s.strip().title() for s in unique_raw]

    print(f"\n🔍 Normalizando {len(unique_raw)} valores únicos de sector...")

    # Modelo multilingüe ligero (~90 MB, se descarga solo la primera vez)
    model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    embeddings = model.encode(unique_normalized, normalize_embeddings=True)

    # DBSCAN con métrica coseno (1 - similitud)
    # min_samples=1 → ningún punto es outlier forzosamente
    clustering = DBSCAN(eps=eps, min_samples=1, metric="cosine").fit(embeddings)
    labels = clustering.labels_

    # Frecuencia original (para elegir canónico)
    freq = Counter(sectores_raw)

    # Agrupar por cluster
    clusters: dict[int, list[str]] = {}
    for raw_val, label in zip(unique_raw, labels):
        clusters.setdefault(label, []).append(raw_val)

    # Elegir canónico por cada cluster
    mapping: dict[str, str] = {}
    print("\n📊 Clusters detectados:")
    for label, members in sorted(clusters.items()):
        # Ordenar: primero por frecuencia desc, luego por longitud desc
        canonical = sorted(
            members,
            key=lambda v: (freq.get(v, 0), len(v)),
            reverse=True
        )[0]
        # Title Case como forma final
        canonical_clean = canonical.strip().title()
        print(f"   Cluster {label:>3}: {members}  →  '{canonical_clean}'")
        for m in members:
            mapping[m] = canonical_clean

    return mapping


def normalize_sectors(rows: list[dict]) -> list[dict]:
    """Aplica la normalización semántica a la columna 'sector' de todas las filas."""
    sectores_raw = [r.get("sector", "") for r in rows if r.get("sector", "").strip()]

    if not sectores_raw:
        print("⚠️  No se encontraron valores de sector para normalizar.")
        return rows

    mapping = build_sector_mapping(sectores_raw)

    for row in rows:
        raw = row.get("sector", "")
        if raw.strip():
            row["sector"] = mapping.get(raw, raw.strip().title())

    print(f"\n✅ Sectores normalizados correctamente.")
    return rows


# ── Guardado ─────────────────────────────────────────────────────────────────

def save_csv(rows: list[dict], path: str = "./soluciones_cred.csv"):
    fields = [
        "nombre", "entidad", "sector", "categoria",
        "descripcion", "propuesta_de_valor", "sobre_la_entidad",
        "url_herramienta", "url_detalle",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n✅ CSV guardado: {path}  ({len(rows)} filas)")


# ── Main ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    rows = scrape_all()
    rows = normalize_sectors(rows)
    save_csv(rows)