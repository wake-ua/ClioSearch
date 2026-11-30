<div id="top"></div>

<div align="center">
  <h1><strong>CLIO Search Service</strong></h1>
  <p><em>Advanced search system for multiple data spaces, enabling semantic and intelligent discovery of resources across heterogeneous datasets beyond traditional keyword-based approaches.</em></p>
</div>

<br>

<details>
  <summary><strong>Table of Contents</strong></summary>
  <ol>
    <li><a href="#objectives">Objectives</a></li>
    <li><a href="#technology">Technology</a></li>
    <li>
      <a href="#installation-and-usage">Installation and Usage</a>
      <ul>
        <li><a href="#deployment">Deployment</a></li>
      </ul>
    </li>
    <li><a href="#authors--contributors">Authors / Contributors</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#funding-information">Funding Information</a></li>
    <li>
      <a href="#references">References</a>
      <ul>
        <li><a href="#articles">Articles (Template)</a></li>
        <li><a href="#conferences">Conferences (Template)</a></li>
      </ul>
    </li>
    <li><a href="#contact">Contact</a></li>
  </ol>
</details>

---

`<span id="objectives">`

# Objectives

The main objective of this project is to provide an advanced search service for multiple data spaces, enabling intelligent discovery of digital resources across heterogeneous data spaces through semantic and language-based techniques.

Specific goals include:

- Enabling search capabilities that go beyond traditional keyword-based approaches by leveraging embeddings and large language model (LLM)-based techniques across multiple data spaces.
- Supporting web-based search over assets and datasets published in different data spaces through a unified search interface.
- Storing and querying semantic representations (embeddings) of resources from multiple data spaces using a vector database.
- Providing mechanisms for the continuous update, synchronization, and maintenance of indexed resources across data spaces.
- Ensuring scalability and extensibility of the search infrastructure to support the integration of new data spaces, orchestration tools, and additional services.

---

`<span id="technology">`

# Technology

The project is primarily implemented using the following technologies:

- Python
- Qdrant
- Heleade Data Space API
- Docker
- Apache Airflow

---

`<span id="installation-and-usage">`

# Installation and Usage

This repository contains multiple services deployed as independent Docker containers. At a high level, the system is composed of:

- A Qdrant container for vector storage and similarity search.
- A search service container exposing the search functionality.
- An indexing and maintenance container responsible for generating, updating, and cleaning embeddings.

Each component includes its own configuration files and dependency definitions. Deployment is managed through Docker, allowing the full system to be built and launched without manual dependency installation.

---

`<span id="deployment">`

## Deployment

The CLIO Search Service is deployed using Docker Compose and is intended to be executed from the project root.

### Services

- **Qdrant**: Vector database used to store and query embeddings.
- **Search service**: Backend service exposing semantic search functionality.
- **Indexer**: Service responsible for indexing, updating, and maintaining embeddings stored in Qdrant.

### Running the system

1. Clone the repositorygit clone https://github.com/data4selles/clio-search-service.git
2. Start all services
   docker compose up

### Indexing DAG (Airflow)

`airflow/dags/clio_complete_index_dag.py` (DAG `clio_complete_index`, monthly) indexes every data space into Qdrant: Heleade, datos.gob.es, VegDS, AgrospAI, NEREIDAS, ForestDS, EPData, bitDS, RAISE, EOSC4Cancer, the Language Data Space (corpora and lexical resources only), CEADS and Europeana (one entry per institution; needs the Airflow Variable `EUROPEANA_API_KEY`). See [docs/data-spaces.md](docs/data-spaces.md) for where each catalogue comes from and its particularities.

- **Deploy:** copy the file into the Airflow server's bind-mounted `dags/` folder; Airflow reloads it automatically. It can then be triggered manually from the UI.
- **Cleanup:** after each data space is indexed, the datasets no longer present in its catalogue are removed from Qdrant. Nothing is deleted if the indexer fails or the catalogue returns less than 50% of what is stored (likely a temporary outage). To force the cleanup of a data space, list it in the optional Airflow Variable `CLIO_CLEANUP_FORCE` (comma-separated, e.g. `LDS,RAISE`).

---

`<span id="authors--contributors">`

# Authors / Contributors

- Alejandro Sellés Pérez 
- José Melgearejo Hernández
- Alberto Berenguer Pastor
- María de los Ángeles Ortega Rivas

---

`<span id="license">`

# License

This project is distributed under the MIT License.

---

`<span id="funding-information">`

# Funding Information

This research project is supported by:

<p align="center">
  <img src="front-clio/src/assets/banner-nextgeneration.png" alt="Financiado por la Unión Europea - NextGenerationEU" width="700" />
</p>


- Project: Descubrimiento de datos basado en CatáLogos Inteligentes para espacios de datOs (CLIO)
- Funding organization/institution: Ministerio para la Transformación Digital y de la Función Pública.
- Program or grant: Convocatoria 2024 para la concesión de ayudas, en el ámbito de la digitalización, para la transformación digital de los sectores productivos estratégicos mediante el desarrollo de productos y servicios tecnológicos para espacios de datos.
- Project code / reference: TSI-100130-2024-69.
- Duration: 01/11/2024 – 31/08/2026

# Contact

For questions, collaborations, or further information:

- Email: wake@dlsi.ua.es
- Website: https://wake.dlsi.ua.es/

<p align="right">(<a href="#top">back to top</a>)</p>
