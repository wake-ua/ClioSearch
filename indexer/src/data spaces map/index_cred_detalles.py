import json
import time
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

COLUMNS = ["ccaa", "descripcion", "promotor", "web", "sector", "estado", "acronimo", "_color", "_web_min"]


# ─────────────────────────────────────────────
# PAYLOADS
# ─────────────────────────────────────────────
def build_payload_tabla(restart_tokens=None) -> dict:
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
        "queries": [{
            "Query": {"Commands": [{"SemanticQueryDataShapeCommand": {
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
                        {"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Id Proyecto Gestión"}}], "Values": [[{"Literal": {"Value": "null"}}], [{"Literal": {"Value": "'P-0445|TSI-100130-2024-0053'"}}]]}}}}}
                    ],
                    "OrderBy": [{"Direction": 1, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Acrónimo"}}}],
                },
                "Binding": binding,
                "ExecutionMetricsKind": 1,
            }}]},
            "QueryId": "",
            "ApplicationContext": {
                "DatasetId": "8d6b1d32-bbd4-41a2-8452-82bdb252aa38",
                "Sources": [{"ReportId": "f28f87e1-4d77-49de-a632-fe45fe88fd68", "VisualId": "4e4a7a71e19d21dd420f"}],
            },
        }],
        "cancelQueries": [],
        "modelId": 3753863,
    }


def build_payload_email(row: dict) -> dict:
    """
    Construye el payload para obtener el email de un espacio de datos concreto.
    Usa los 7 campos del row como filtros, igual que hace el Power BI al abrir el detalle.
    """
    def lit(val):
        return {"Literal": {"Value": f"'{val}'"}}

    # Filtros de identidad del proyecto (los mismos 7 que usa el visual)
    filtros_proyecto = [
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Acrónimo"}}],           "Values": [[lit(row["acronimo"])]]}}},
        {"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Código de convocatoria"}}], "Values": [[lit("Productos / Servicios")]]}}}}},
        {"Condition": {"Not": {"Expression": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Id Proyecto Gestión"}}],              "Values": [[lit("null")], [lit("P-0445|TSI-100130-2024-0053")]]}}}}},
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "CCAA"}}],                "Values": [[lit(row["ccaa"])]]}}},
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Descripción publicable"}}], "Values": [[lit(row["descripcion"])]]}}},
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Promotor"}}],            "Values": [[lit(row["promotor"])]]}}},
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Web de difusión"}}],     "Values": [[lit(row["web"])]]}}},
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Sector proyecto"}}],     "Values": [[lit(row["sector"])]]}}},
        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d11"}}, "Property": "Estado de proyecto"}}],  "Values": [[lit(row["estado"])]]}}},
    ]

    return {
        "version": "1.0.0",
        "queries": [{
            "Query": {"Commands": [{"SemanticQueryDataShapeCommand": {
                "Query": {
                    "Version": 2,
                    "From": [
                        {"Name": "d1",  "Entity": "dim_contactos",        "Type": 0},
                        {"Name": "d11", "Entity": "dim_proyecto_gestion", "Type": 0},
                    ],
                    "Select": [
                        {"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Email"}, "Name": "dim_contactos.Email", "NativeReferenceName": "Email"},
                    ],
                    "Where": [
                        # Solo contactos marcados como visibles en web
                        {"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Contacto Web"}}], "Values": [[lit("Sí")]]}}},
                        *filtros_proyecto,
                    ],
                    "OrderBy": [{"Direction": 2, "Expression": {"Column": {"Expression": {"SourceRef": {"Source": "d1"}}, "Property": "Email"}}}],
                },
                "Binding": {
                    "Primary": {"Groupings": [{"Projections": [0], "Subtotal": 1}]},
                    "DataReduction": {"DataVolume": 3, "Primary": {"Window": {"Count": 500}}},
                    "Version": 1,
                },
                "ExecutionMetricsKind": 1,
            }}]},
            "QueryId": "",
            "ApplicationContext": {
                "DatasetId": "8d6b1d32-bbd4-41a2-8452-82bdb252aa38",
                "Sources": [{"ReportId": "f28f87e1-4d77-49de-a632-fe45fe88fd68", "VisualId": "d661a37ad2c23961c0a3"}],
            },
        }],
        "cancelQueries": [],
        "modelId": 3753863,
    }


# ─────────────────────────────────────────────
# FETCH
# ─────────────────────────────────────────────
def fetch(payload: dict) -> dict:
    resp = requests.post(
        API_URL,
        headers=HEADERS,
        json=payload,
        params={"synchronous": "true"},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ─────────────────────────────────────────────
# PARSERS DSR
# ─────────────────────────────────────────────
def parse_tabla(response_json: dict) -> tuple[list[dict], list | None]:
    ds = response_json["results"][0]["result"]["data"]["dsr"]["DS"][0]
    value_dicts = ds.get("ValueDicts", {})
    rows_raw = ds["PH"][0]["DM0"]
    n_cols = len(COLUMNS)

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
            lst = value_dicts.get(col_dict_map.get(col_idx), [])
            if 0 <= raw < len(lst):
                return lst[raw]
        return raw

    records = []
    prev = [None] * n_cols

    for row in rows_raw:
        c, r, null_mask = row.get("C", []), row.get("R", 0), row.get("Ø", 0)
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
        rec = dict(zip(COLUMNS, current))
        rec.pop("_color", None)
        rec.pop("_web_min", None)
        records.append(rec)

    return records, ds.get("RT")


def parse_email(response_json: dict) -> list[str]:
    """
    Extrae los emails de la respuesta DSR.
    El email viene directamente en row['G0'], sin ValueDicts.
    """
    try:
        ds = response_json["results"][0]["result"]["data"]["dsr"]["DS"][0]
        rows_raw = ds["PH"][0].get("DM0", [])
        emails = []
        for row in rows_raw:
            email = row.get("G0")
            if email and isinstance(email, str) and "@" in email:
                emails.append(email)
        return emails
    except Exception:
        return []


# ─────────────────────────────────────────────
# OBTENER TABLA PRINCIPAL
# ─────────────────────────────────────────────
def get_tabla() -> pd.DataFrame:
    all_records = []
    restart_tokens = None
    page = 1

    while True:
        print(f"📄 Tabla principal — página {page}...")
        raw = fetch(build_payload_tabla(restart_tokens))
        records, restart_tokens = parse_tabla(raw)
        all_records.extend(records)
        print(f"   → {len(records)} filas (total: {len(all_records)})")

        if not restart_tokens or len(records) < 500:
            break
        page += 1

    df = pd.DataFrame(all_records)
    df["acronimo"] = df["acronimo"].astype(str).str.strip()
    df = df[df["acronimo"] != ""].reset_index(drop=True)
    return df


# ─────────────────────────────────────────────
# ENRIQUECER CON EMAILS
# ─────────────────────────────────────────────
def enrich_emails(df: pd.DataFrame, delay: float = 0.3) -> pd.DataFrame:
    """
    Para cada fila del DataFrame, lanza la query de email y añade el resultado.
    delay: segundos entre peticiones para no saturar la API.
    """
    emails_list = []
    total = len(df)

    for i, row in df.iterrows():
        acronimo = row["acronimo"]

        # Saltamos filas con campos nulos críticos
        if not row["acronimo"] or not row["ccaa"] or not row["descripcion"] \
                or not row["promotor"] or not row["sector"] or not row["estado"]:
            print(f"  [{i+1}/{total}] ⚠️  {acronimo} — faltan campos, omitido")
            emails_list.append(None)
            continue

        try:
            payload = build_payload_email(row.to_dict())
            raw = fetch(payload)

            emails = parse_email(raw)
            email_str = "; ".join(emails) if emails else None
            print(f"  [{i+1}/{total}] ✅ {acronimo} → {email_str or '(sin email)'}")
            emails_list.append(email_str)
        except Exception as e:
            print(f"  [{i+1}/{total}] ❌ {acronimo} — error: {e}")
            emails_list.append(None)

        time.sleep(delay)

    df = df.copy()
    df["email"] = emails_list
    return df


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
if __name__ == "__main__":
    # 1. Obtener tabla completa
    print("=" * 60)
    print("PASO 1 — Obteniendo tabla de espacios de datos")
    print("=" * 60)
    df = get_tabla()
    print(f"\n✅ {len(df)} espacios de datos obtenidos\n")

    # 2. Enriquecer con emails
    print("=" * 60)
    print("PASO 2 — Obteniendo emails")
    print("=" * 60)
    df = enrich_emails(df, delay=0.3)

    # 3. Resumen
    con_email = df["email"].notna().sum()
    print(f"\n✅ Emails obtenidos: {con_email} de {len(df)}")

    # 4. Exportar
    cols_export = ["acronimo", "promotor", "sector", "estado", "ccaa", "web", "email", "descripcion"]
    df[cols_export].to_csv("espacios_elegibles_con_email.csv", index=False, encoding="utf-8-sig")
    print("💾 Exportado a espacios_elegibles_con_email.csv")

    # Vista previa
    print("\nMuestra:")
    print(df[["acronimo", "promotor", "email"]].head(10).to_string())