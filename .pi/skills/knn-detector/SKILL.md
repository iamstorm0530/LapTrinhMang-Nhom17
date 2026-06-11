---
name: knn-detector
description: Score log-message embeddings with sklearn NearestNeighbors using k=5 and export the top 100 anomalies.
---

# KNN Detector

Use this skill to detect anomalous log messages based on average distance to nearest neighbors.

## Inputs

- `data/processed/embeddings.npy`
- `data/processed/embeddings_meta.json`

The detector uses the metadata file to recover the matching parsed-log records so each anomaly includes the original `line_number`, `source_file`, and `message`.

## Method

- Load embeddings from `embeddings.npy`
- Fit `sklearn.neighbors.NearestNeighbors`
- Use `k = 5`
- For each embedding, compute the average distance to its nearest neighbors
- Normalize anomaly scores to the range `0.0` to `1.0`
- Export the top 100 highest-scoring anomalies

## Output

- `data/output/knn.json`

## Run

```bash
python .pi/skills/knn-detector/knn_detector.py
```

## Notes

- Works on Windows Git Bash.
- If there are fewer than 6 embeddings, the script automatically uses the largest valid neighbor count.
