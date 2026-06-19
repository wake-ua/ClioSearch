from pathlib import Path
import string
import pandas as pd
import numpy as np
from scipy.spatial.distance import cdist
from sklearn.cluster import KMeans

_model = None

def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        device = 'cuda'
        _model = SentenceTransformer('jinaai/jina-embeddings-v2-base-en', trust_remote_code=True, device=device)
    return _model

def process_dataframe(df):
    model = get_model()
    rows = np.array([
        model.encode(", ".join(map(str, filter(pd.notna, row))))
        for row in df.values.tolist()
    ])
    return rows

def clustering(df, embeddings, max_rows: int = 20):
    kmeans = KMeans(n_clusters=max_rows)
    kmeans.fit(embeddings)
    centroids = kmeans.cluster_centers_
    distances = cdist(embeddings, centroids, 'euclidean')
    positions = np.argmin(distances, axis=0)
    final_rows = df.iloc[positions]
    return final_rows

def reduce_by_cluster(df: pd.DataFrame, max_rows: int):
    emb_dataset = process_dataframe(df)
    return clustering(df, emb_dataset, max_rows)

# MAIN METHOD
def create_reduced_csv(input_path: Path, output_path: Path, max_rows: int = 20, method: string = 'random') -> None:
    df = pd.read_csv(input_path, sep=None, engine="python")

    if len(df) <= max_rows:
        df.to_csv(output_path, index=False)
        return

    df.drop_duplicates(inplace=True)
    reduced_df = None

    if method == 'first_rows':
        reduced_df = df.head(max_rows)

    elif method == 'random':
        reduced_df = df.sample(n=max_rows)
    
    elif method == 'cluster':
        reduced_df = reduce_by_cluster(df, max_rows)

    reduced_df.to_csv(output_path, index=False)