"""
index_data_spaces.py
====================
Indexa espacios de datos desde dos fuentes:
  1. CRED  – https://cred.digital.gob.es/kit-de-espacios-de-datos/espacios-de-datos-elegibles
  2. Radar – https://www.dataspaces-radar.org/

Une ambas fuentes en un DataFrame unificado, deduplicando por nombre
(normalizado: sin acentos, minúsculas) y combinando la información
de ambas fuentes en una sola fila.
"""

import re
import json
import unicodedata
import requests
import pandas as pd
from bs4 import BeautifulSoup


# ══════════════════════════════════════════════════════════════════════
# UTILIDADES COMUNES
# ══════════════════════════════════════════════════════════════════════

def normalize_name(text: str) -> str:
    """
    Elimina acentos, convierte a minúsculas y quita espacios extra.
    Se usa como clave de deduplicación.
    """
    if not text:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(text))
    ascii_str = nfkd.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", ascii_str).strip().lower()


def merge_rows(row_a: pd.Series, row_b: pd.Series) -> pd.Series:
    """
    Combina dos filas priorizando valores no nulos.
    Para columnas compartidas, si ambas tienen valor se concatenan
    con ' | ' para no perder información.
    """
    merged = {}
    all_keys = set(row_a.index) | set(row_b.index)
    for key in all_keys:
        va = row_a.get(key)
        vb = row_b.get(key)
        is_empty = lambda v: v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == ""
        if is_empty(va) and is_empty(vb):
            merged[key] = None
        elif is_empty(va):
            merged[key] = vb
        elif is_empty(vb):
            merged[key] = va
        else:
            # Ambas tienen valor: si son iguales no duplicamos
            if str(va).strip() == str(vb).strip():
                merged[key] = va
            else:
                merged[key] = f"{va} | {vb}"
    return pd.Series(merged)


# ══════════════════════════════════════════════════════════════════════
# FUENTE 1 – CRED (espacios de datos elegibles)
# ══════════════════════════════════════════════════════════════════════

CRED_API_URL = (
    "https://wabi-north-europe-i-primary-api.analysis.windows.net"
    "/public/reports/querydata"
)
CRED_HEADERS = {
    "Content-Type": "application/json;charset=UTF-8",
    "X-PowerBI-ResourceKey": "38d879f2-61b0-4671-b547-374e3779a63c",
    "Accept": "application/json, text/plain, */*",
}
CRED_COLUMNS = [
    "ccaa", "description", "promoter", "website",
    "sector", "status", "name",
    "_color", "_web_min",
]


def _cred_build_payload(restart_tokens=None) -> dict:
    binding = {
        "Primary": {"Groupings": [{"Projections": [0, 1, 2, 3, 4, 5, 6, 7, 8]}]},
        "DataReduction": {"DataVolume": 3, "Primary": {"Window": {"Count": 500}}},
        "SuppressedJoinPredicates": [7, 8],
        "Version": 1,
    }
    if restart_tokens:
        binding["DataReduction"]["Primary"]["Window"]["RestartTokens"] = restart_tokens

    return {
        "version": "1.0.0",
        "queries": [
            {
                "Query": {
                    "Commands": [
                        {
                            "SemanticQueryDataShapeCommand": {
                                "Query": {
                                    "Version": 2,
                                    "From": [
                                        {"Name": "d1", "Entity": "dim_proyecto_gestion", "Type": 0},
                                        {"Name": "_",  "Entity": "_Medidas",             "Type": 0},
                                    ],
                                    "Select": [
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "CCAA"},                  "Name": "dim_proyecto_gestion.CCAA",                       "NativeReferenceName": "CCAA1"},
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Descripción publicable"}, "Name": "dim_proyecto_gestion.cr092_descripcionpublicable", "NativeReferenceName": "Descripción"},
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Promotor"},               "Name": "dim_proyecto_gestion.Promotor",                   "NativeReferenceName": "Promotor1"},
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Web de difusión"},         "Name": "dim_proyecto_gestion.Web difusión",               "NativeReferenceName": "Web"},
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Sector proyecto"},         "Name": "dim_proyecto_gestion.Sector proyecto",            "NativeReferenceName": "Sector"},
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Estado de proyecto"},      "Name": "dim_proyecto_gestion.Estado de proyecto",         "NativeReferenceName": "Estado"},
                                        {"Column":      {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Acrónimo"},                "Name": "dim_proyecto_gestion.Acrónimo",                   "NativeReferenceName": "Nombre"},
                                        {"Measure":     {"Expression": {"SourceRef": {"Source": "_"}},  "Property": "ColorFila"},               "Name": "_Medidas.ColorFila"},
                                        {"Aggregation": {"Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Web de difusión"}}, "Function": 3}, "Name": "Min(dim_proyecto_gestion.Web de difusión)"},
                                    ],
                                    "Where": [
                                        {"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Código de convocatoria"}}], "Values": [[{"Literal": {"Value": "'Productos / Servicios'"}}]]}}}}},
                                        {"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Id Proyecto Gestión"}}],  "Values": [[{"Literal": {"Value": "null"}}], [{"Literal": {"Value": "'P-0445|TSI-100130-2024-0053'"}}]]}}}}}
                                    ],
                                    "OrderBy": [{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Acrónimo"}}}],
                                },
                                "Binding": binding,
                                "ExecutionMetricsKind": 1,
                            }
                        }
                    ]
                },
                "QueryId": "",
                "ApplicationContext": {
                    "DatasetId": "8d6b1d32-bbd4-41a2-8452-82bdb252aa38",
                    "Sources": [{"ReportId": "f28f87e1-4d77-49de-a632-fe45fe88fd68", "VisualId": "4e4a7a71e19d21dd420f"}],
                },
            }
        ],
        "cancelQueries": [],
        "modelId": 3753863,
    }


def _cred_fetch_page(restart_tokens=None) -> dict:
    resp = requests.post(
        CRED_API_URL,
        headers=CRED_HEADERS,
        json=_cred_build_payload(restart_tokens),
        params={"synchronous": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _cred_parse_dsr(response_json: dict) -> tuple[list[dict], list | None]:
    ds = response_json["results"][0]["result"]["data"]["dsr"]["DS"][0]
    value_dicts = ds.get("ValueDicts", {})
    rows_raw = ds["PH"][0]["DM0"]
    n_cols = len(CRED_COLUMNS)

    col_dict_map = {}
    for row in rows_raw:
        if "S" in row:
            for i, s_entry in enumerate(row["S"]):
                dn = s_entry.get("DN")
                if dn:
                    col_dict_map[i] = dn
            break

    def resolve(col_idx, raw):
        if isinstance(raw, str):
            return raw
        if isinstance(raw, int):
            dict_name = col_dict_map.get(col_idx)
            if dict_name:
                lst = value_dicts.get(dict_name, [])
                if 0 <= raw < len(lst):
                    return lst[raw]
        return raw

    records = []
    prev = [None] * n_cols

    for row in rows_raw:
        c         = row.get("C", [])
        r         = row.get("R", 0)
        null_mask = row.get("Ø", 0)

        current = list(prev)
        c_idx = 0

        for col_idx in range(n_cols):
            if (r >> col_idx) & 1:
                pass
            elif (null_mask >> col_idx) & 1:
                current[col_idx] = None
            else:
                if c_idx < len(c):
                    current[col_idx] = resolve(col_idx, c[c_idx])
                    c_idx += 1
                else:
                    current[col_idx] = None

        prev = list(current)
        record = dict(zip(CRED_COLUMNS, current))
        record.pop("_color", None)
        record.pop("_web_min", None)
        records.append(record)

    restart_tokens = ds.get("RT")
    return records, restart_tokens


def get_cred(from_file: str = None) -> pd.DataFrame:
    """Obtiene todos los espacios de datos elegibles del CRED."""
    all_records = []
    restart_tokens = None
    page = 1

    while True:
        print(f"  [CRED] Pagina {page}...")
        if from_file and page == 1:
            with open(from_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = _cred_fetch_page(restart_tokens)

        records, restart_tokens = _cred_parse_dsr(raw)
        all_records.extend(records)
        print(f"  [CRED]    -> {len(records)} registros (total: {len(all_records)})")

        if not restart_tokens or len(records) < 500:
            break
        page += 1

    df = pd.DataFrame(all_records)
    df["name"] = df["name"].astype(str).str.strip()
    df = df[df["name"] != ""].reset_index(drop=True)
    df["source"] = "CRED"
    return df


# ══════════════════════════════════════════════════════════════════════
# FUENTE 2 – RADAR (dataspaces-radar.org)
# ══════════════════════════════════════════════════════════════════════

RADAR_API_URL = "https://wabi-germany-west-central-primary-api.analysis.windows.net/public/reports/querydata"
RADAR_HEADERS = {
    "Content-Type": "application/json;charset=UTF-8",
    "X-PowerBI-ResourceKey": "210e85cd-4915-4805-82c0-393944fe31e3",
    "Accept": "application/json, text/plain, */*",
}
RADAR_PAYLOAD = {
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


def _radar_fetch_raw() -> dict:
    resp = requests.post(
        RADAR_API_URL,
        headers=RADAR_HEADERS,
        json=RADAR_PAYLOAD,
        params={"synchronous": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def _radar_parse_profile(html: str) -> dict:
    """Convierte el HTML de un perfil Radar en un diccionario plano."""
    soup = BeautifulSoup(html, "html.parser")
    entry = {}

    h2 = soup.find("h2")
    entry["name"] = h2.get_text(strip=True) if h2 else None

    h3 = soup.find("h3")
    # headline → description si no hay descripción propia
    entry["description"] = h3.get_text(strip=True) if h3 else None

    link = soup.find("a", string=re.compile("Visit Website", re.I))
    entry["website"] = link["href"] if link else None

    cop_span = soup.find("span", style=re.compile("color: #555"))
    entry["community_of_practice"] = cop_span.get_text(strip=True) if cop_span else None

    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) == 2:
                key = tds[0].get_text(strip=True)
                val = tds[1].get_text(separator="; ", strip=True)
                key_norm = key.lower().strip()
                key_norm = re.sub(r"[^a-z0-9]+", "_", key_norm).strip("_")
                # Mapeo de columnas Radar → esquema común
                if key_norm == "sectors":
                    key_norm = "sector"
                entry[key_norm] = val if val and val != "-" else None

            elif len(tds) == 4:
                funding_type = tds[0].get_text(strip=True)
                used = tds[1].get_text(strip=True)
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


def _radar_extract_html_rows(response_json: dict) -> list[str]:
    ds = response_json["results"][0]["result"]["data"]["dsr"]["DS"][0]
    rows_raw = ds["PH"][0]["DM0"]
    htmls = []
    for row in rows_raw:
        g0 = row.get("G0")
        if g0 and isinstance(g0, str) and g0.strip().startswith("<"):
            htmls.append(g0)
    return htmls


def get_radar(from_file: str = None) -> pd.DataFrame:
    """Obtiene todos los data spaces del Radar como DataFrame."""
    print("  [Radar] Fetching datos...")
    if from_file:
        with open(from_file, "r", encoding="utf-8") as f:
            raw = json.load(f)
    else:
        raw = _radar_fetch_raw()

    html_rows = _radar_extract_html_rows(raw)
    print(f"  [Radar] -> {len(html_rows)} perfiles extraidos")

    records = [_radar_parse_profile(html) for html in html_rows]
    df = pd.DataFrame(records)
    df["name"] = df["name"].astype(str).str.strip()
    df = df[df["name"] != ""].reset_index(drop=True)
    df["source"] = "Radar"
    return df


# ══════════════════════════════════════════════════════════════════════
# UNIFICACIÓN Y DEDUPLICACIÓN
# ══════════════════════════════════════════════════════════════════════

# Orden de columnas "comunes" que aparecen al inicio del DataFrame final
PRIORITY_COLUMNS = [
    "name",
    "description",
    "website",
    "sector",
    "status",
    "promoter",
    "ccaa",
    "countries",
    "geographical_focus",
    "development_stage",
    "community_of_practice",
    "source",
]


def unify(df_cred: pd.DataFrame, df_radar: pd.DataFrame) -> pd.DataFrame:
    """
    Combina ambos DataFrames y deduplica por nombre normalizado.
    Filas presentes en ambas fuentes se fusionan en una sola.
    """
    # Añadir clave de deduplicación
    df_cred  = df_cred.copy()
    df_radar = df_radar.copy()
    df_cred["_key"]  = df_cred["name"].apply(normalize_name)
    df_radar["_key"] = df_radar["name"].apply(normalize_name)

    # Índice por clave
    cred_dict  = {row["_key"]: row for _, row in df_cred.iterrows()}
    radar_dict = {row["_key"]: row for _, row in df_radar.iterrows()}

    all_keys = set(cred_dict) | set(radar_dict)
    merged_rows = []

    for key in sorted(all_keys):
        in_cred  = key in cred_dict
        in_radar = key in radar_dict

        if in_cred and in_radar:
            row = merge_rows(cred_dict[key], radar_dict[key])
            row["source"] = "CRED + Radar"
        elif in_cred:
            row = cred_dict[key]
        else:
            row = radar_dict[key]

        merged_rows.append(row)

    df = pd.DataFrame(merged_rows)

    # Eliminar columna auxiliar
    df = df.drop(columns=["_key"], errors="ignore")

    # Reordenar: columnas prioritarias primero, luego el resto alfabético
    present_priority = [c for c in PRIORITY_COLUMNS if c in df.columns]
    rest = sorted(c for c in df.columns if c not in PRIORITY_COLUMNS)
    df = df[present_priority + rest].reset_index(drop=True)

    return df


# ══════════════════════════════════════════════════════════════════════
# PUNTO DE ENTRADA PRINCIPAL
# ══════════════════════════════════════════════════════════════════════

def get_all_data_spaces(
    cred_from_file: str = None,
    radar_from_file: str = None,
) -> pd.DataFrame:
    """
    Obtiene, unifica y deduplica todos los espacios de datos.

    Args:
        cred_from_file:  ruta a JSON local para CRED  (None = petición real)
        radar_from_file: ruta a JSON local para Radar (None = petición real)

    Returns:
        DataFrame unificado con una fila por espacio de datos.
    """
    print("Indexando CRED...")
    df_cred = get_cred(from_file=cred_from_file)
    print(f"  {len(df_cred)} espacios desde CRED\n")

    print("Indexando Radar...")
    df_radar = get_radar(from_file=radar_from_file)
    print(f"  {len(df_radar)} espacios desde Radar\n")

    print("Unificando y deduplicando...")
    df = unify(df_cred, df_radar)

    only_cred  = (df["source"] == "CRED").sum()
    only_radar = (df["source"] == "Radar").sum()
    both       = (df["source"] == "CRED + Radar").sum()
    print(f"  Solo CRED:       {only_cred}")
    print(f"  Solo Radar:      {only_radar}")
    print(f"  Ambas fuentes:   {both}")
    print(f"  TOTAL: {len(df)} espacios de datos unicos\n")

    return df


if __name__ == "__main__":

    df = get_all_data_spaces()

    print(f"Columnas ({len(df.columns)}):")
    print(df.columns.tolist())

    print(f"\nMuestra (primeras 10 filas, columnas clave):")
    cols_show = [c for c in PRIORITY_COLUMNS if c in df.columns]
    print(df[cols_show].head(10).to_string())

    print(f"\nDistribución por sector:")
    print(df["sector"].value_counts().head(15))

    print(f"\nDistribución por fuente:")
    print(df["source"].value_counts())

    # ── Exportar ────────────────────────────────────────────────────
    df.to_csv("data_spaces_unified.csv", index=False, encoding="utf-8-sig")
    print("\nExportado a data_spaces_unified.csv")