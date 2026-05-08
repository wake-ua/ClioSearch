"""
Scraper de soluciones del CRED (https://cred.digital.gob.es/soluciones)
Extrae: nombre, entidad, sector, categoria, descripcion, propuesta_de_valor,
        sobre_la_entidad, url_detalle, url_herramienta

Requisitos:
    pip install requests beautifulsoup4

Uso:
    python scraper_cred.py
    → genera: soluciones_cred.csv
"""

import csv
import time
import requests
from bs4 import BeautifulSoup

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


def get_soup(url: str) -> BeautifulSoup:
    resp = requests.get(url, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def get_detail_urls(cat_url: str) -> list[dict]:
    """Devuelve lista de {url_detalle, nombre, descripcion_corta} de una categoría."""
    soup = get_soup(BASE_URL + cat_url)
    results = []

    for article in soup.select("article.dnt-card-generic"):
        # Nombre: div.dnt-date p
        nombre_tag = article.select_one("div.dnt-date p")
        nombre = nombre_tag.get_text(strip=True) if nombre_tag else ""

        # Descripción corta: primer <p> en div.dnt-text que no sea el sector
        desc_corta = ""
        sector_previo = ""
        text_div = article.select_one("div.dnt-text")
        if text_div:
            paras = text_div.find_all("p")
            for p in paras:
                # El sector va en <b> dentro de un <p>
                b = p.find("b")
                if b:
                    sector_previo = b.get_text(strip=True)
                else:
                    if not desc_corta:
                        desc_corta = p.get_text(strip=True)

        # URL detalle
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

    # ── Nombre: h1 ──────────────────────────────────────────────────────────
    h1 = soup.find("h1", class_="cmp-title__text")
    if h1:
        data["nombre"] = h1.get_text(strip=True)

    # ── Sector: <b> dentro del col-lg-3 lateral ─────────────────────────────
    col3 = soup.select_one("div.col-lg-3")
    if col3:
        b = col3.find("b")
        if b:
            data["sector"] = b.get_text(strip=True)

    # ── URL herramienta: botón "Página web" ──────────────────────────────────
    for a in soup.find_all("a", class_="dnt-cmp-btn"):
        if "Página web" in a.get_text():
            data["url_herramienta"] = a.get("href", "")
            break

    # ── Bloque principal: col-lg-9 ───────────────────────────────────────────
    # Estructura fija en orden:
    #   div.cmp-text.dnt-txt-title-100  → entidad         (p sin <b>)
    #   div.cmp-text.dnt-title-default  → descripción     (p)
    #   div.cmp-text.dnt-txt-title-100  → "Propuesta de valor"  (se salta)
    #   div.cmp-text.dnt-title-default  → propuesta       (ul > li)
    #   div.cmp-text.dnt-txt-title-100  → "Sobre la Entidad"    (se salta)
    #   div.cmp-text.dnt-title-default  → sobre_entidad   (p)

    col9 = soup.select_one("div.col-lg-9")
    if not col9:
        return data

    # Todos los div.cmp-text dentro del col-lg-9, en orden de aparición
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
            # "Propuesta de valor" — lo saltamos
            if "dnt-txt-title-100" in clases:
                state = "propuesta"

        elif state == "propuesta":
            if "dnt-title-default" in clases:
                items = [li.get_text(strip=True) for li in bloque.find_all("li")]
                data["propuesta_de_valor"] = " | ".join(items) if items else texto
                state = "sobre_header"

        elif state == "sobre_header":
            # "Sobre la Entidad" — lo saltamos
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
                # Rellenar nombre/entidad desde la tarjeta si el detalle no lo capturó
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
            time.sleep(0.5)  # cortés con el servidor

    return rows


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


if __name__ == "__main__":
    rows = scrape_all()
    save_csv(rows)