---
name: embedding-generator
description: Generate sentence-transformer embeddings from parsed syslog messages using all-MiniLM-L6-v2, with optional limit, service, and source filtering.
---

# Embedding Generator

Use this skill to create vector embeddings from `data/processed/parsed_logs.json` for Topic 04.

## Input

- `data/processed/parsed_logs.json`

The script embeds only the `message` field from each parsed log record.

## Outputs

- `data/processed/embeddings.npy`
- `data/processed/embeddings_meta.json`

## Model

- `all-MiniLM-L6-v2`

## Run

```bash
python .pi/skills/embedding-generator/generate_embeddings.py
```

### Examples

```bash
python .pi/skills/embedding-generator/generate_embeddings.py --limit 5000
python .pi/skills/embedding-generator/generate_embeddings.py --service sshd
python .pi/skills/embedding-generator/generate_embeddings.py --limit 5000 --service sshd
python .pi/skills/embedding-generator/generate_embeddings.py --source ssh.log
python .pi/skills/embedding-generator/generate_embeddings.py --source ssh.log --limit 10000
```

## Notes

- Works on Windows Git Bash.
- Uses batch encoding and writes the `.npy` file incrementally to avoid large memory spikes.
- Prints total records, embedded records, model used, and output paths.
