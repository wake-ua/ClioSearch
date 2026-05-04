## 🌟 Highlights

Open data portals provide datasets of great potential value; however, they are often poorly structured, incomplete, or difficult to search effectively. Relevant information may be missing, poorly described, or scattered across multiple platforms

This custom search service aims to improve the user experience by adapting the information retrieval process and centralizing data from different open data portals into a single access point. In parallel, other research projects within the group focus on data cleaning and quality improvement, which directly benefits the effectiveness of the search system.

## ℹ️ Overview

This project focuses on the development of an open data search service backed by the **Qdrant** vector database. It is designed to store and search datasets composed of metadata (such as title and description) as well as tabular information (headers and content).

The application is implemented using **FastAPI** and served with **Uvicorn**, providing a lightweight and efficient API for semantic and filtered search.

## 📄 Domain Adaptation

At present, the search service is not intended to be adapted to other data domains. The current implementation is specifically focused on open data resources indexed in Qdrant.

## 🔧 Setup

It is recommended to create a dedicated virtual environment to avoid conflicts with other projects. Dependencies can be installed using:

```{bash}
pip install -r requirements.txt
```

The service requires an active **Qdrant** database. Before performing any search, the **indexer service must have been executed successfully**. The script (e.g. `indexer/src/dev/dev_complete_index.py`), which is automatically executed when the indexer starts, is responsible for:

1. Creating the required collections in **Qdrant** (if they do not already exist).
2. Indexing the available data.

## 🧩 Execution Examples

Run the search service:

```
uvicorn main:app --port 8002
```

Search by query:

```
http://127.0.0.1:8002/search?q=Tourism
```

Search using filters:

```
http://127.0.0.1:8002/search?theme=Economy
```

Search by query and filters:

```
http://127.0.0.1:8002/search?q=Tourism&theme=Economy
```

The service also supports filtering by location (geo), start date (temporal_start), and end date (temporal_end).

## 🎯 Current Objective

Current work focuses on result presentation, user interface improvements, and result clustering techniques.
