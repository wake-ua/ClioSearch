import re
import json
import requests
import pandas as pd
from bs4 import BeautifulSoup


# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
API_URL = "https://wabi-germany-west-central-primary-api.analysis.windows.net/public/reports/querydata"

HEADERS = {
    "Content-Type": "application/json;charset=UTF-8",
    "X-PowerBI-ResourceKey": "210e85cd-4915-4805-82c0-393944fe31e3",
    "Accept": "application/json, text/plain, */*",
}

PAYLOAD = {
    "version": "1.0.0",
    "queries": [
        {
            "Query": {
                "Commands": [
                    {
                        "SemanticQueryDataShapeCommand": {
                            "Query": {
                                "Version": 2,
                                "From": [{"Name": "a", "Entity": "All Data", "Type": 0}],
                                "Select": [
                                    {
                                        "Column": {
                                            "Expression": {"SourceRef": {"Source": "a"}},
                                            "Property": "FormattedProfileWithTable",
                                        },
                                        "Name": "All Data.Profile",
                                        "NativeReferenceName": "FormattedProfileWithTable",
                                    }
                                ],
                            },
                            "Binding": {
                                "Primary": {"Groupings": [{"Projections": [0]}]},
                                "DataReduction": {
                                    "DataVolume": 4,
                                    "Primary": {"Top": {"Count": 500}},
                                },
                                "Version": 1,
                            },
                            "ExecutionMetricsKind": 1,
                        }
                    }
                ]
            },
            "QueryId": "",
            "ApplicationContext": {
                "DatasetId": "7d5bd82b-10bb-488c-99d1-ddf99434a7c6",
                "Sources": [
                    {
                        "ReportId": "8c3e7f43-2fa7-4a08-bec4-28188d0d33cb",
                        "VisualId": "ae61e91880a5e2dfc73e",
                    }
                ],
            },
        }
    ],
    "cancelQueries": [],
    "modelId": 444073,
}


# ─────────────────────────────────────────────
# FETCH
# ─────────────────────────────────────────────
def fetch_raw() -> dict:
    resp = requests.post(
        API_URL,
        headers=HEADERS,
        json=PAYLOAD,
        params={"synchronous": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ─────────────────────────────────────────────
# PARSE HTML PROFILE → dict
# ─────────────────────────────────────────────
def parse_profile(html: str) -> dict:
    """
    Convierte el HTML de un entry profile en un diccionario plano.
    
    Extrae:
      - name, headline, website
      - community_of_practice
      - Todos los pares clave/valor de las tablas (challenge, solution,
        sectors, countries, funding_source, connectors, building blocks, etc.)
      - Financiación (EU, Government, Private, Other)
    """
    soup = BeautifulSoup(html, "html.parser")

    entry = {}

    # ── Nombre y headline ─────────────────────────────────────────────
    h2 = soup.find("h2")
    entry["name"] = h2.get_text(strip=True) if h2 else None

    h3 = soup.find("h3")
    entry["headline"] = h3.get_text(strip=True) if h3 else None

    # ── Website ───────────────────────────────────────────────────────
    link = soup.find("a", string=re.compile("Visit Website", re.I))
    entry["website"] = link["href"] if link else None

    # ── Community of Practice ─────────────────────────────────────────
    cop_span = soup.find("span", style=re.compile("color: #555"))
    entry["community_of_practice"] = cop_span.get_text(strip=True) if cop_span else None

    # ── Pares clave/valor de tablas de 2 columnas ─────────────────────
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) == 2:
                key = tds[0].get_text(strip=True)
                val = tds[1].get_text(separator="; ", strip=True)
                # Normaliza key → snake_case
                key_norm = key.lower().strip()
                key_norm = re.sub(r"[^a-z0-9]+", "_", key_norm).strip("_")
                entry[key_norm] = val if val and val != "-" else None

            # Tabla de financiación (4 columnas): Funding Type | Used | Amount | Details
            elif len(tds) == 4:
                funding_type = tds[0].get_text(strip=True)
                used = tds[1].get_text(strip=True)   # "V" = sí
                amount = tds[2].get_text(strip=True)
                details = tds[3].get_text(strip=True)
                if funding_type and funding_type not in ("Funding Type",):
                    key_norm = "funding_" + re.sub(r"[^a-z0-9]+", "_", funding_type.lower()).strip("_")
                    entry[key_norm] = {
                        "used": used == "V",
                        "amount": amount or None,
                        "details": details or None,
                    }

    return entry


# ─────────────────────────────────────────────
# PARSE DSR → lista de HTMLs
# ─────────────────────────────────────────────
def extract_html_rows(response_json: dict) -> list[str]:
    """Extrae los HTMLs crudos del formato DSR de Power BI."""
    ds = response_json["results"][0]["result"]["data"]["dsr"]["DS"][0]
    rows_raw = ds["PH"][0]["DM0"]

    htmls = []
    for row in rows_raw:
        # El HTML viene en G0 directamente (sin compresión con ValueDicts)
        g0 = row.get("G0")
        if g0 and isinstance(g0, str) and g0.strip().startswith("<"):
            htmls.append(g0)

    return htmls


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
def get_dataspaces(from_file: str = None) -> pd.DataFrame:
    """
    Obtiene todos los data spaces del radar como DataFrame.
    
    Args:
        from_file: ruta a un JSON guardado localmente (para desarrollo sin red).
                   Si es None, hace la petición al API.
    """
    if from_file:
        with open(from_file, "r", encoding="utf-8") as f:
            raw = json.load(f)
    else:
        raw = fetch_raw()

    html_rows = extract_html_rows(raw)
    print(f"HTMLs extraídos: {len(html_rows)}")

    records = [parse_profile(html) for html in html_rows]
    df = pd.DataFrame(records)

    # Limpieza básica
    df["name"] = df["name"].astype(str).str.strip()
    df = df[df["name"] != ""].reset_index(drop=True)

    return df


# ─────────────────────────────────────────────
# EJECUCIÓN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    # En desarrollo: usa el archivo local
    # En producción: quita from_file para que haga la petición real
    df = get_dataspaces()

    print(f"\n✅ {len(df)} data spaces")
    print(f"\nColumnas disponibles ({len(df.columns)}):")
    print(df.columns.tolist())

    print(f"\nMuestra de campos clave:")
    cols_show = ["name", "headline", "sectors", "development_stage",
                 "countries", "geographical_focus", "funding_source",
                 "reference_architecture_used", "data_space_connectors"]
    cols_show = [c for c in cols_show if c in df.columns]
    print(df[cols_show].head(5).to_string())

    print(f"\nDistribución Countries (top 15):")
    print(df["countries"].value_counts().head(15))

    # ── Exportar (descomentar si se necesita) ──────────────────────────
    df.to_csv("dataspaces_radar_full.csv", index=False, encoding="utf-8")
    # df.to_json("dataspaces_radar_full.json", orient="records", force_ascii=False, indent=2)
    # ───────────────────────────────────────────────────────────────────