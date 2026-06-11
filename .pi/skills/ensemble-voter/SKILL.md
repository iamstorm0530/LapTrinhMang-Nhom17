---
name: ensemble-voter
description: Combine centroid and kNN anomaly outputs into a final ensemble score and export the top 100 anomalies.
---

# Ensemble Voter

Use this skill to combine the centroid detector and kNN detector outputs into one final anomaly ranking.

## Inputs

- `data/output/centroid.json`
- `data/output/knn.json`

## Join Keys

Records are matched using:

- `line_number`
- `source_file`

## Final Score

```text
0.5 * centroid_score + 0.5 * knn_score
```

If a record appears in only one detector output, the missing score is treated as `0.0`.

## Output

- `data/output/anomaly.json`

Each anomaly record contains:

- `line_number`
- `source_file`
- `message`
- `centroid_score`
- `knn_score`
- `final_score`

## Export

- Top 100 anomalies
- Summary statistics

## Run

```bash
python .pi/skills/ensemble-voter/ensemble_vote.py
```

## Notes

- Works on Windows Git Bash.
- Uses the union of centroid and kNN anomaly candidates before ranking by final score.
