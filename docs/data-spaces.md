# Indexed Data Spaces

This document describes the data spaces that CLIO offers in its front end, where each catalogue comes from and what is particular about each one. All of them are indexed by the Airflow DAG `airflow/dags/clio_complete_index_dag.py` (DAG `clio_complete_index`, monthly).

Figures are approximate and were taken in November 2026. Most catalogues change over time.

## How indexing works

Every data space has its own indexer function (`indexar_<space>`) in the DAG, and all of them follow the same steps.

1. **Fetch** the catalogue from the data space's public API.
2. **Map** each dataset to CLIO's common record with title, description, organisation (`participant`), keywords, country, licence, dates and a link (`resource_paths`) to the dataset's page in the original portal. This link is the "View dataset" button in the front end.
3. **Index** the title and the description as embeddings (model `microsoft/harrier-oss-v1-0.6b`, 1024 dimensions) in the Qdrant collections `titulos` and `descripciones`.

Each record is stored with a stable id (`<dataset id>::<suffix>`), so re-running the DAG updates existing records instead of duplicating them. The indexers run one after another. If one fails, the error is logged and the rest continue.

**Removing datasets that disappear.** After a data space is indexed, the records that are no longer in its catalogue are deleted from Qdrant. Nothing is deleted if the indexer fails, or if the catalogue returns less than 50% of what is stored (most likely a temporary outage). To force the cleanup of a data space anyway, list its name in the optional Airflow Variable `CLIO_CLEANUP_FORCE` (comma-separated, e.g. `LDS,RAISE`).

## Summary

| Data space | Domain | Source | What is indexed | Records |
|---|---|---|---|---|
| Heleade | Protected natural areas | Federated Catalog (EDC) | All assets, up to the `LIMIT` Variable | 150+ |
| VegDS | Agriculture | VegDS public API | Assets whose origin is VegDS | 200+ |
| AgrospAI | Agrifood / AI | AgrospAI Ocean Node | Datasets tagged `agrospai` | ~300 |
| NEREIDAS | Marine | EDC public catalogue | All datasets | 90+ |
| ForestDS | Forestry / environment | ArcGIS Hub DCAT-AP 3.0 | All datasets | 30+ |
| bitDS | Tourism (Balearic Islands) | EDC catalogue query | All datasets | ~765 |
| RAISE | Research (health, sciences…) | RAISE marketplace API | Public datasets without test entries | ~150 |
| EOSC4Cancer | Health / cancer | MOLGENIS GraphQL | Biobanks, registries, cohorts, trials | ~160 |
| LDS | Language data | LDS Federated Catalog | Corpora and lexical resources | ~40–100 (varies) |
| CEADS | Agriculture | DCAT-AP catalogue | All datasets | ~19 |
| Europeana | Cultural heritage | Europeana Search + Entity APIs (key) | One record per institution | ~3,000 |

## Data spaces in detail

### Heleade
- **Source:** the Federated Catalog of the Heleade data space (EDC). Its host comes from the Airflow Variable `FEDERATED_CATALOG_HOST`.
- **Particularities:**
  - The Variable `LIMIT` caps how many assets are requested. If it is lowered, the cleanup step can delete assets that are simply beyond the limit.
  - The asset page needs the provider's connection id in the URL (`?provider=provider-ebird`). The Federated Catalog does not give it per dataset, so it is read from the portal's public API (`/api/catalog/assets`). With a generic value the page fails to load.
- **Link:** the asset's page in the Heleade portal (`dataspace.heleade.iuii.ua.es/catalog/<id>?provider=<provider>`).

### VegDS
- **Source:** the VegDS public catalogue API.
- **Particularities:** the API also returns assets from other origins, so only those whose origin is `VegDS` are kept.
- **Link:** the asset's page in the VegDS marketplace.

### AgrospAI
- **Source:** the metadata API of AgrospAI's own Ocean Node (`ocean-node.agrospai.udl.cat/api/aquarius/assets/metadata/query`), no login.
- **Particularities:**
  - In November 2026 the portal moved from Pontus-X to Ocean Enterprise. It now only accepts asset ids of the form `did:ope:…`, so the old `did:op:…` assets from the Pontus-X Aquarius give "The url is not for a valid DID".
  - Only datasets tagged `agrospai`, not in "purgatory" (withdrawn) and with an active NFT are kept.
  - The node ignores paging with `from`, so the whole catalogue is requested at once. The indexer stops with an error if the response fills the page size, because there could be more.
- **Link:** the asset's page in the AgrospAI portal (`portal.agrospai.udl.cat/asset/did:ope:…`).

### NEREIDAS
- **Source:** the public EDC catalogue of NEREIDAS, the marine data space of the University of Murcia.
- **Particularities:** the portal has no public page per dataset. The closest one is the provider's public profile, which lists all its datasets.
- **Link:** the provider's profile (`nereidas.um.es/perfil/<participant id>`).

### ForestDS
- **Source:** the ArcGIS Hub DCAT-AP 3.0 feed of the CTFC (Forest Science and Technology Centre of Catalonia).
- **Particularities:** each item is enriched with a second request to the ArcGIS items API to get fuller metadata.
- **Link:** the dataset's landing page in the ArcGIS Hub.

### bitDS
- **Source:** the EDC catalogue of the Balearic Islands Tourism Data Space (`POST www.bitds.eu/api/catalog/query-dcat/datasets`), paged 100 at a time, no login.
- **Particularities:**
  - Some titles and descriptions come in several languages (`es`, `en`, `ca`), and Spanish or English is used.
  - The provider is identified by a DID, which is turned into a readable name.
  - The dataset page needs the provider's full DID in the URL. A short name returns a 404.
- **Link:** the dataset's page in the bitDS portal.

### RAISE
- **Source:** the public API of the RAISE dataset marketplace (`api.portal.raise-science.eu/dataset/marketplace`), paged, no login.
- **Particularities:**
  - The marketplace contains many test uploads. Datasets whose title contains words like "test", "demo" or "dummy", or whose description is "lorem ipsum", are skipped. Datasets with a description shorter than 50 characters are also skipped. About 297 are received and about 151 are kept.
  - Browsing is public, but downloading needs a free account, and some datasets also need the owner's approval. This is shown as the access rights.
- **Link:** the dataset's page in the marketplace (`portal.raise-science.eu/dataset-marketplace/<id>`).

### EOSC4Cancer
- **Source:** the GraphQL API of the MOLGENIS catalogue (`molgeniscatalogue.org/catalogue/graphql`), filtered to the networks "EOSC4Cancer" and "EOSC4Cancer Use Cases".
- **Particularities:**
  - The records are data resources (biobanks, registries, cohorts, clinical trials), not downloadable files. Access to samples and data must be requested from each resource.
  - The acronym is added to the title, e.g. "… (ACRONYM)".
- **Link:** the resource's page in the EOSC4Cancer catalogue.

### LDS (European Language Data Space)
- **Source:** the federated catalogue behind the LDS marketplace (`ldssetup.ilsp.gr/fc/search`), 20 offers per page.
- **Particularities:**
  - Only corpora and lexical/conceptual resources are indexed. Models and tools are left out.
  - Test entries are skipped, but legitimate "test set" corpora are kept.
  - **The catalogue is dynamic.** It is federated across the providers' connectors, and an offer disappears while its provider's connector is offline. The count went from 119 to 46 in one day. Links to offers that disappeared stop working until the offer comes back. This is the reason the cleanup step exists, and why it may skip LDS when the drop is sharp.
- **Link:** the offer's page (`language-data-space.eu/catalogue/view-offer/<id>`).

### CEADS (Common European Agricultural Data Space)
- **Source:** the public DCAT-AP (JSON-LD) catalogue (`ceads.eu/api/v1/catalog`), in a single request.
- **Particularities:**
  - CEADS does not hold the data. It lists datasets and puts the user in touch with the provider or data-sharing initiative.
  - Its descriptions just repeat the title, so CLIO composes one from the sector, provider and country, and marks high-value datasets.
  - Two datasets partly overlap with AgrospAI but are kept because they are not identical.
- **Link:** the dataset's page in CEADS (`ceads.eu/explore/datasets/<id>`).

### Europeana
- **Source:** the Europeana Search API and Entity API. They need an API key, stored in the Airflow Variable `EUROPEANA_API_KEY`. Without it, only Europeana fails and the other data spaces are indexed as usual.
- **Particularities:**
  - Europeana aggregates about 63 million object records (paintings, photos, books, recordings…). Indexing them one by one would bury every other data space, so CLIO creates **one record per institution** (museum, library or archive), e.g. "Museo Galileo – Istituto e Museo di Storia della Scienza".
  - Europeana's "datasets" were not used as the unit, because they are technical submission batches with internal names, and some mix objects from hundreds of institutions.
  - The description is built from a summary of the institution's objects (types, dates, languages, rights) plus five example titles, together with the institution's own description when Europeana has one.
  - The title includes the institution's name in its original language as well as in English, so that searches in other languages also find it.
  - Only institutions that hold at least 10 objects are indexed. Aggregators (e.g. Hispana or the Deutsche Digitale Bibliothek) do not appear, because they pass on other institutions' objects rather than holding their own.
  - If more than 5% of the institutions fail to load, the indexer stops, so that a partial run does not trigger the cleanup.
  - The object counts can differ slightly from what the Europeana website shows, because the website hides the lowest-quality records by default.
- **Link:** the institution's page on Europeana (`europeana.eu/en/collections/organisation/<id>`). For the few institutions without such a page, the link is a Europeana search filtered by the institution.

## Adding a new data space

1. Write a `fetch_<space>_catalog` function and an `indexar_<space>` function in the DAG, following an existing one. bitDS and CEADS are short examples.
2. Give the records a stable id and a `data_space` name, and set `resource_paths` to the dataset's page in the original portal.
3. Register the indexer in the list inside `ejecutar_indexacion_clio`.
4. In the front end, add the data space's catalogue URL to `catalogsUrls` in `front-clio/src/components/ResultCard.vue` and a card to `front-clio/src/views/AboutView.vue`.
5. Add a row to both copies of `data_spaces_unified.csv`, in `front-clio/public/` and `indexer/src/data spaces map/`, which must stay identical.
