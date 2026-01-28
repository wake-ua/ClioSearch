import requests
import time
import traceback
from pathlib import Path

# ================================================================
# CONFIG
# ================================================================

from shared.config import FC_QUERY_URL

CONSUMER_MANAGEMENT_URL = "http://search-connector:27193/management/v3"
CONSUMER_API_KEY = "***REMOVED***"

PROVIDER_ID = "provider-ebird"
PROVIDER_PROTOCOL_URL = "http://provider-ebird:17194/protocol"

# Donde el provider enviará los datos
DATA_DESTINATION = {
    "type": "HttpData",
    "baseUrl": "http://request-logger:4000/api/consumer/store"
}

# ================================================================
# HELPERS
# ================================================================

def headers():
    return {
        "Content-Type": "application/json",
        "x-api-key": CONSUMER_API_KEY
    }

# ================================================================
# STEP 1 — FETCH FEDERATED CATALOG
# ================================================================

def fetch_catalog():
    """
    Returns ALL assets from the federated catalog
    """
    body = {
        "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
        "@type": "QuerySpec",
        "offset": 0,
        "limit": 1000,
        "filterExpression": []
    }

    r = requests.post(
        FC_QUERY_URL,
        headers={"Content-Type": "application/json"},
        json=body,
        timeout=30
    )
    r.raise_for_status()

    catalogs = r.json()
    return catalogs[0].get("dcat:dataset", [])

# ================================================================
# STEP 2 — CONTRACT NEGOTIATION
# ================================================================

def negotiate(sample_asset_id, contract_offer):
    """
    Starts a contract negotiation for a SAMPLE asset
    """
    body = {
        "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
        "@type": "ContractRequest",
        "counterPartyAddress": PROVIDER_PROTOCOL_URL,
        "protocol": "dataspace-protocol-http",
        "policy": contract_offer
    }

    r = requests.post(
        f"{CONSUMER_MANAGEMENT_URL}/contractnegotiations",
        headers=headers(),
        json=body,
        timeout=30
    )

    if r.status_code != 200:
        raise RuntimeError(r.text)

    return r.json()["@id"]

# ================================================================
# STEP 3 — WAIT FOR FINALIZED
# ================================================================

def wait_for_finalized(negotiation_id):
    """
    Polls the negotiation until FINALIZED and returns contractAgreementId
    """
    while True:
        r = requests.get(
            f"{CONSUMER_MANAGEMENT_URL}/contractnegotiations/{negotiation_id}",
            headers={"x-api-key": CONSUMER_API_KEY},
            timeout=30
        )
        r.raise_for_status()

        data = r.json()
        state = data.get("state")

        if state == "FINALIZED":
            return data["contractAgreementId"]

        if state in ("DECLINED", "ERROR", "TERMINATED"):
            raise RuntimeError(f"Negotiation failed: {state}")

        time.sleep(2)

# ================================================================
# STEP 4 — TRANSFER
# ================================================================

def transfer(sample_asset_id, contract_agreement_id):
    """
    Starts the transfer process for a SAMPLE asset
    """
    body = {
        "@context": { "@vocab": "https://w3id.org/edc/v0.0.1/ns/" },
        "@type": "TransferRequestDto",
        "connectorId": PROVIDER_ID,
        "counterPartyAddress": PROVIDER_PROTOCOL_URL,
        "contractId": contract_agreement_id,
        "assetId": sample_asset_id,
        "protocol": "dataspace-protocol-http",
        "transferType": "HttpData-PUSH",
        "dataDestination": DATA_DESTINATION
    }

    r = requests.post(
        f"{CONSUMER_MANAGEMENT_URL}/transferprocesses",
        headers=headers(),
        json=body,
        timeout=30
    )

    if r.status_code != 200:
        raise RuntimeError(r.text)

    return r.json()["@id"]

# ================================================================
# MAIN
# ================================================================

def main():
    print("\n=== DEV SAMPLES — ONLY cbm:Sample ASSETS ===\n")

    assets = fetch_catalog()
    print(f"[INFO] Total assets in catalog: {len(assets)}")

    # 🔑 FILTRAMOS SOLO SAMPLES
    samples = [
        asset for asset in assets
        if asset.get("@type") == "cbm:Sample"
    ]

    print(f"[INFO] Samples found: {len(samples)}")

    for sample in samples:
        sample_id = sample["@id"]

        try:
            print(f"\n[SAMPLE] {sample_id}")

            policy = sample.get("odrl:hasPolicy")
            if not policy:
                raise RuntimeError("Sample has no contract offer")

            negotiation_id = negotiate(sample_id, policy)
            agreement_id = wait_for_finalized(negotiation_id)
            transfer_id = transfer(sample_id, agreement_id)

            print(f"[OK] Transfer started: {transfer_id}")

        except Exception:
            print(f"[ERROR] Sample failed: {sample_id}")
            traceback.print_exc()

    print("\n=== FINISHED SAMPLES ===\n")

if __name__ == "__main__":
    main()
