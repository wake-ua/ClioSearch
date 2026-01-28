## 🌟 Highlights  

Open data portals provide highly valuable datasets, but they often suffer from inconsistencies, missing information, or poor structure.  
The **indexer service** automates the retrieval, cleaning, and transformation of data from the Federated Catalog, generating embeddings and storing them in **Qdrant** so that the search service can deliver a unified and higher-quality user experience.

By automating the indexing workflow, this service ensures that the search layer always operates on up-to-date and curated data.

## ℹ️ Overview  

This project focuses on the extraction and indexing of open data resources obtained from the **Federated Catalog**.  
The service is responsible for the following tasks:

- Retrieving metadata (title, description).  
- Downloading and processing dataset samples.  
- Transforming samples into tabular data when required.  
- Generating embeddings from textual and tabular information.  
- Creating and populating collections in **Qdrant**.

The application is implemented in **Python** and runs inside a Docker container as part of the overall system.

## 📁 Internal Structure  

The main indexing logic is located in the `src` directory and is divided into two independent workflows:

- **incremental/**  
  Contains the script responsible for incremental updates.  
  This process adds or updates assets in Qdrant that have been created or modified within a recent time window (e.g. the last hour).

- **daily/**  
  Contains the script responsible for daily maintenance.  
  This process performs a cleanup operation, removing from Qdrant the assets that have been deleted from the Federated Catalog.

This separation allows independent scheduling and execution of update and cleanup operations.

## 📄 Domain Adaptation  

At present, this service is not intended to be adapted to other domains or data types.  
The current implementation is specifically tailored to open data assets published through the Federated Catalog.

## 🔧 Setup  

The indexer service is part of the Docker-based environment of the project. To start the system:

```
docker compose build
docker compose up -d
```

Before running the indexer, the following conditions must be met:

1. The **Federated Catalog** must have already loaded the datasets into its MongoDB instance.

2. The required collections must be created manually in Qdrant using the dashboard:

```
http://localhost:6333/dashboard#/console
```

3. Access the indexer container:

```
docker exec -it indexer-service bash
```

4. Run the indexing process:

```
python run_indexer.py
```

## 🧩 Execution Example  

Run the indexer:

```
python run_indexer.py
```

This process performs the following steps:

- Downloads data from the Federated Catalog  
- Cleans and enriches metadata  
- Downloads and transforms dataset samples  
- Generates embeddings  
- Inserts the resulting information into Qdrant  

Once the indexing process is complete, the search service can query Qdrant. Example requests include:

### Standard search:
```
http://localhost:8002/search?q=salamanca
```

### Paginated search:
```
http://localhost:8002/search?q=salamanca&page=2
```

### Filter-based search:
```
http://localhost:8002/search?theme=Economy
```

### Combined search:
```
http://localhost:8002/search?q=salamanca&theme=Economy
```

## 🎯 Current Objective  

Current work focuses on completing the integration of samples obtained through federated negotiation and on automating the indexing and maintenance workflows using a scheduler.
