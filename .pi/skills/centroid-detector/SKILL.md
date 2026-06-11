---
name: centroid-detector
description: Score log-message embeddings by distance to the global centroid and export the top 100 anomalies with summary statistics.
---

# Centroid Detector

Use this skill to rank embedded syslog messages by how far they are from the embedding centroid.

## Inputs

- `data/processed/embeddings.npy`
- `data/processed/embeddings_meta.json`

The detector uses `embeddings_meta.json` to recover the original parsed-log context from the source dataset so each anomaly includes `line_number`, `source_file`, and `message`.

## Method

- Compute the centroid of all embeddings
- Compute Euclidean distance from each embedding to the centroid
- Normalize anomaly scores to the range `0.0` to `1.0`
- Return the top 100 highest-scoring anomalies

## Output

- `data/output/centroid.json`

## Run

```bash
python .pi/skills/centroid-detector/centroid_detector.py
```

## Notes

- Works on Windows Git Bash.
- Expects the embeddings to match the filters recorded in `data/processed/embeddings_meta.json`.
