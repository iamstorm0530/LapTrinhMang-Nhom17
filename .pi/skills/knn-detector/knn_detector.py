#!/usr/bin/env python3
"""Detect anomalies using k-nearest-neighbor distance on embeddings."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sklearn.neighbors import NearestNeighbors

ROOT_DIR = Path(__file__).resolve().parents[3]
EMBEDDINGS_PATH = ROOT_DIR / "data" / "processed" / "embeddings.npy"
META_PATH = ROOT_DIR / "data" / "processed" / "embeddings_meta.json"
OUTPUT_PATH = ROOT_DIR / "data" / "output" / "knn.json"
TOP_K = 100
K_NEIGHBORS = 5


def iter_json_array(path: Path):
    with path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line or line in {"[", "]"}:
                continue
            if line.endswith(","):
                line = line[:-1]
            yield json.loads(line)


def matches_source(record_source: str | None, source_filter: str | None) -> bool:
    if source_filter is None:
        return True
    if not isinstance(record_source, str):
        return False

    normalized_record_source = record_source.replace("\\", "/").casefold()
    normalized_filter = source_filter.replace("\\", "/").casefold()
    return normalized_filter in normalized_record_source


def matches_filter(
    record: dict,
    service_filter: str | None,
    source_filter: str | None,
) -> bool:
    if service_filter is not None and record.get("service") != service_filter:
        return False
    if not matches_source(record.get("source_file"), source_filter):
        return False
    return True


def load_metadata(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_context_records(meta: dict) -> list[dict]:
    input_path = Path(meta["input_path"])
    service_filter = meta.get("service_filter")
    source_filter = meta.get("source_filter")
    limit = meta.get("limit")
    message_field = meta.get("message_field", "message")

    context_records = []
    for record in iter_json_array(input_path):
        if not matches_filter(record, service_filter, source_filter):
            continue

        message = record.get(message_field)
        if not isinstance(message, str) or not message.strip():
            continue

        context_records.append(
            {
                "line_number": record.get("line_number"),
                "source_file": record.get("source_file"),
                "message": message,
            }
        )

        if limit is not None and len(context_records) >= limit:
            break

    return context_records


def normalize_scores(distances: np.ndarray) -> np.ndarray:
    min_distance = float(np.min(distances))
    max_distance = float(np.max(distances))

    if max_distance == min_distance:
        return np.zeros_like(distances, dtype=np.float64)

    return (distances - min_distance) / (max_distance - min_distance)


def compute_knn_distances(embeddings: np.ndarray, k: int) -> tuple[np.ndarray, int]:
    if embeddings.shape[0] == 1:
        return np.zeros(1, dtype=np.float64), 0

    effective_k = min(k, embeddings.shape[0] - 1)
    neighbor_model = NearestNeighbors(n_neighbors=effective_k + 1, metric="euclidean")
    neighbor_model.fit(embeddings)
    distances, _ = neighbor_model.kneighbors(embeddings)

    neighbor_distances = distances[:, 1: effective_k + 1]
    average_distances = np.mean(neighbor_distances, axis=1)
    return average_distances, effective_k


def main() -> None:
    if not EMBEDDINGS_PATH.exists():
        raise FileNotFoundError(f"Missing embeddings file: {EMBEDDINGS_PATH}")
    if not META_PATH.exists():
        raise FileNotFoundError(f"Missing metadata file: {META_PATH}")

    meta = load_metadata(META_PATH)
    embeddings = np.load(EMBEDDINGS_PATH)

    if embeddings.ndim != 2:
        raise ValueError(f"Expected 2D embeddings array, got shape {embeddings.shape}")
    if embeddings.shape[0] == 0:
        raise ValueError("Embeddings array is empty")

    context_records = load_context_records(meta)
    if len(context_records) != embeddings.shape[0]:
        raise ValueError(
            "Context record count does not match embedding count: "
            f"{len(context_records)} != {embeddings.shape[0]}"
        )

    knn_distances, effective_k = compute_knn_distances(embeddings, K_NEIGHBORS)
    anomaly_scores = normalize_scores(knn_distances)

    ranked_indices = np.argsort(-anomaly_scores)[: min(TOP_K, len(context_records))]
    top_anomalies = []
    for index in ranked_indices.tolist():
        record = context_records[index]
        top_anomalies.append(
            {
                "line_number": record["line_number"],
                "source_file": record["source_file"],
                "message": record["message"],
                "knn_distance": float(knn_distances[index]),
                "anomaly_score": float(anomaly_scores[index]),
            }
        )

    output = {
        "summary_statistics": {
            "total_embeddings": int(embeddings.shape[0]),
            "embedding_dimension": int(embeddings.shape[1]),
            "k": int(effective_k),
            "mean_knn_distance": float(np.mean(knn_distances)),
            "max_knn_distance": float(np.max(knn_distances)),
            "min_knn_distance": float(np.min(knn_distances)),
            "top_k": len(top_anomalies),
            "embeddings_path": EMBEDDINGS_PATH.as_posix(),
            "metadata_path": META_PATH.as_posix(),
            "input_path": meta.get("input_path"),
            "service_filter": meta.get("service_filter"),
            "source_filter": meta.get("source_filter"),
            "limit": meta.get("limit"),
            "model_name": meta.get("model_name"),
        },
        "top_anomalies": top_anomalies,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(output, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    print(f"Loaded embeddings: {embeddings.shape[0]}")
    print(f"K used: {effective_k}")
    print(f"Output path: {OUTPUT_PATH.as_posix()}")


if __name__ == "__main__":
    main()
