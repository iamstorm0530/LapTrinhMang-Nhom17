#!/usr/bin/env python3
"""Combine centroid and kNN anomaly outputs into a final ensemble ranking."""

from __future__ import annotations

import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
CENTROID_PATH = ROOT_DIR / "data" / "output" / "centroid.json"
KNN_PATH = ROOT_DIR / "data" / "output" / "knn.json"
OUTPUT_PATH = ROOT_DIR / "data" / "output" / "anomaly.json"
TOP_K = 100


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def build_index(records: list[dict], score_field: str) -> dict[tuple[int, str], dict]:
    index: dict[tuple[int, str], dict] = {}

    for record in records:
        key = (record["line_number"], record["source_file"])
        index[key] = {
            "line_number": record["line_number"],
            "source_file": record["source_file"],
            "message": record.get("message"),
            score_field: float(record.get("anomaly_score", 0.0)),
        }

    return index


def main() -> None:
    if not CENTROID_PATH.exists():
        raise FileNotFoundError(f"Missing centroid input: {CENTROID_PATH}")
    if not KNN_PATH.exists():
        raise FileNotFoundError(f"Missing knn input: {KNN_PATH}")

    centroid_data = load_json(CENTROID_PATH)
    knn_data = load_json(KNN_PATH)

    centroid_records = centroid_data.get("top_anomalies", [])
    knn_records = knn_data.get("top_anomalies", [])

    centroid_index = build_index(centroid_records, "centroid_score")
    knn_index = build_index(knn_records, "knn_score")

    all_keys = sorted(set(centroid_index) | set(knn_index))
    combined_records = []

    for key in all_keys:
        centroid_record = centroid_index.get(key, {})
        knn_record = knn_index.get(key, {})

        line_number, source_file = key
        message = centroid_record.get("message") or knn_record.get("message") or ""
        centroid_score = float(centroid_record.get("centroid_score", 0.0))
        knn_score = float(knn_record.get("knn_score", 0.0))
        final_score = 0.5 * centroid_score + 0.5 * knn_score

        combined_records.append(
            {
                "line_number": line_number,
                "source_file": source_file,
                "message": message,
                "centroid_score": centroid_score,
                "knn_score": knn_score,
                "final_score": final_score,
            }
        )

    combined_records.sort(
        key=lambda record: (
            record["final_score"],
            record["centroid_score"],
            record["knn_score"],
        ),
        reverse=True,
    )

    top_anomalies = combined_records[: min(TOP_K, len(combined_records))]
    final_scores = [record["final_score"] for record in combined_records]

    summary_statistics = {
        "centroid_input_path": CENTROID_PATH.as_posix(),
        "knn_input_path": KNN_PATH.as_posix(),
        "output_path": OUTPUT_PATH.as_posix(),
        "centroid_candidates": len(centroid_records),
        "knn_candidates": len(knn_records),
        "joined_records": len(combined_records),
        "top_k": len(top_anomalies),
        "mean_final_score": float(sum(final_scores) / len(final_scores)) if final_scores else 0.0,
        "max_final_score": float(max(final_scores)) if final_scores else 0.0,
        "min_final_score": float(min(final_scores)) if final_scores else 0.0,
        "centroid_weight": 0.5,
        "knn_weight": 0.5,
    }

    output = {
        "summary_statistics": summary_statistics,
        "top_anomalies": top_anomalies,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(output, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    print(f"Centroid candidates: {len(centroid_records)}")
    print(f"KNN candidates: {len(knn_records)}")
    print(f"Joined records: {len(combined_records)}")
    print(f"Output path: {OUTPUT_PATH.as_posix()}")


if __name__ == "__main__":
    main()
