---
name: anomaly-reporter
description: Generate a structured SSH/syslog anomaly report from ensemble output using OpenAI gpt-4o-mini.
---

# Anomaly Reporter

Use this skill to turn `data/output/anomaly.json` into a human-readable and structured security report for the **Syslog Anomaly Ensemble Detector**.

## Inputs

- `data/output/anomaly.json`

The script reads the top 20 anomalies from the ensemble output before report generation to reduce token usage.

## Outputs

- `data/output/report.json`
- `data/output/report.md`

## Model

- `gpt-4o-mini`

## Workflow

1. Read the top 20 anomalies from `data/output/anomaly.json`
2. Deduplicate anomalies by exact `message` text
3. Group repeated events into one unique anomaly record
4. Count repeated occurrences for each grouped message
5. Keep the highest anomaly score for each grouped message as `highest_score`
6. Send grouped anomalies to `gpt-4o-mini` for explanation generation
7. Generate per-anomaly fields:
   - `severity`
   - `possible_attack`
   - `explanation`
   - `recommendation`
8. Generate summary statistics and a `Threat Summary`
9. Write structured JSON and Markdown outputs

## Report Features

### Deduplication by message text

Repeated anomalies with the same `message` are merged into a single report entry.

### Grouping repeated events

Grouped anomalies preserve one representative record while summarizing all repeated occurrences.

### Occurrence counting

Each grouped anomaly includes:

- `occurrences`: how many times that exact message appeared in the top anomalies
- `highest_score`: the highest ensemble score seen for that message

### Threat Summary generation

The Markdown and JSON outputs include a threat summary covering:

- brute force attempts
- authentication failures
- possible reconnaissance activity

### Severity classification

Each grouped anomaly is assigned one of:

- `low`
- `medium`
- `high`

### GPT-4o-mini explanation generation

`gpt-4o-mini` generates concise:

- `severity`
- `possible_attack`
- `explanation`
- `recommendation`

based on the grouped message text, occurrence count, and highest anomaly score.

## Example Output

### Example grouped JSON entry

```json
{
  "line_number": 496,
  "source_file": "data/raw/ssh.log",
  "message": "Invalid user PlcmSpIp from 103.99.0.122",
  "occurrences": 2,
  "highest_score": 0.8352659008068857,
  "severity": "medium",
  "possible_attack": "brute force",
  "explanation": "Repeated invalid user attempts from a single IP.",
  "recommendation": "Block the IP address and monitor for further attempts."
}
```

### Example Markdown sections

- `# Syslog Anomaly Report`
- `## Summary`
- `## Threat Summary`
- `## Top Anomalies`
- `## Recommendations`

## Run

```bash
python .pi/skills/anomaly-reporter/generate_report.py
```

## Notes

- Works on Windows Git Bash.
- Loads `OPENAI_API_KEY` from the environment or `.env`.
- Builds both machine-readable JSON and a Markdown report.
- Reports only unique grouped anomalies after deduplication.
