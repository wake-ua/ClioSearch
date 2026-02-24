import json
import requests
import pandas as pd

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
API_URL = (
    "https://wabi-north-europe-i-primary-api.analysis.windows.net"
    "/public/reports/querydata"
)

HEADERS = {
    "Content-Type": "application/json;charset=UTF-8",
    "X-PowerBI-ResourceKey": "38d879f2-61b0-4671-b547-374e3779a63c",
    "Accept": "application/json, text/plain, */*",
}

# Nombres de columna en orden de Projections [0..8]
COLUMNS = ["ccaa", "descripcion", "promotor", "web", "sector", "estado", "acronimo", "_color", "_web_min"]


def build_payload(restart_tokens=None) -> dict:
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


# ─────────────────────────────────────────────
# FETCH
# ─────────────────────────────────────────────
def fetch_page(restart_tokens=None) -> dict:
    resp = requests.post(
        API_URL,
        headers=HEADERS,
        json=build_payload(restart_tokens),
        params={"synchronous": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ─────────────────────────────────────────────
# PARSE DSR con ValueDicts
# ─────────────────────────────────────────────
def parse_dsr(response_json: dict) -> tuple[list[dict], list | None]:
    """
    Parsea el formato DSR de Power BI para tablas con ValueDicts.

    Estructura clave:
      - ValueDicts: {"D0": [...], "D1": [...], ...}  listas de valores únicos
      - Primera fila tiene S[] que mapea col_idx → dict_name (DN)
      - Cada fila tiene:
          C  → lista de valores (int=índice en dict, str=valor literal)
          R  → bitmask: bit i=1 significa col i REPITE valor anterior (no ocupa slot en C)
          Ø  → bitmask: bit i=1 significa col i es NULL (no ocupa slot en C)
    """
    ds = response_json["results"][0]["result"]["data"]["dsr"]["DS"][0]
    value_dicts = ds.get("ValueDicts", {})
    rows_raw = ds["PH"][0]["DM0"]
    n_cols = len(COLUMNS)

    # Mapeo col_idx → nombre de dict, leído de la primera fila que tenga S
    col_dict_map = {}
    for row in rows_raw:
        if "S" in row:
            for i, s_entry in enumerate(row["S"]):
                dn = s_entry.get("DN")
                if dn:
                    col_dict_map[i] = dn
            break

    def resolve(col_idx: int, raw):
        """Devuelve el valor real: busca en dict si es int, o retorna directo si es str."""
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
        r         = row.get("R", 0)   # repeat bitmask
        null_mask = row.get("Ø", 0)   # null bitmask

        current = list(prev)
        c_idx = 0

        for col_idx in range(n_cols):
            if (r >> col_idx) & 1:
                pass  # repite → no toca current[col_idx] ni avanza c_idx
            elif (null_mask >> col_idx) & 1:
                current[col_idx] = None  # nulo explícito
            else:
                if c_idx < len(c):
                    current[col_idx] = resolve(col_idx, c[c_idx])
                    c_idx += 1
                else:
                    current[col_idx] = None

        prev = list(current)

        record = dict(zip(COLUMNS, current))
        record.pop("_color", None)
        record.pop("_web_min", None)
        records.append(record)

    restart_tokens = ds.get("RT")
    return records, restart_tokens


# ─────────────────────────────────────────────
# MAIN — con paginación automática
# ─────────────────────────────────────────────
def get_espacios_elegibles(from_file: str = None) -> pd.DataFrame:
    """
    Obtiene todos los espacios de datos elegibles del CRED.

    Args:
        from_file: ruta a un JSON guardado localmente (para desarrollo sin red).
    """
    all_records = []
    restart_tokens = None
    page = 1

    while True:
        print(f"📄 Fetching página {page}...")

        if from_file and page == 1:
            with open(from_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = fetch_page(restart_tokens)

        records, restart_tokens = parse_dsr(raw)
        all_records.extend(records)
        print(f"   → {len(records)} registros (total acumulado: {len(all_records)})")

        if not restart_tokens or len(records) < 500:
            break
        page += 1

    df = pd.DataFrame(all_records)
    df["acronimo"] = df["acronimo"].astype(str).str.strip()
    df = df[df["acronimo"] != ""].reset_index(drop=True)

    return df


# ─────────────────────────────────────────────
# EJECUCIÓN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    # Para desarrollo con archivo local (guarda la respuesta de Postman como response.json):
    # df = get_espacios_elegibles(from_file="response.json")

    df = get_espacios_elegibles()

    print(f"\n✅ {len(df)} espacios de datos elegibles")
    print(f"\nColumnas: {df.columns.tolist()}")

    print(f"\nMuestra (primeros 10):")
    print(df[["acronimo", "promotor", "sector", "estado", "ccaa"]].head(10).to_string())

    print(f"\nDistribución por Sector:")
    print(df["sector"].value_counts())

    print(f"\nDistribución por Estado:")
    print(df["estado"].value_counts())

    print(f"\nDistribución por CCAA (top 10):")
    print(df["ccaa"].value_counts().head(10))

    # Exportar
    df.to_csv("espacios_elegibles.csv", index=False, encoding="utf-8-sig")
    print("\n💾 Exportado a espacios_elegibles.csv")