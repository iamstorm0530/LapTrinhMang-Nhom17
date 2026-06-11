---
name: syslog-parser
description: Parse Topic 04 syslog datasets into normalized JSON for downstream anomaly detection. Reads Linux and SSH raw logs, adds source metadata, and writes data/processed/parsed_logs.json.
---

# Syslog Parser

Use this skill when you need to convert the raw Topic 04 log files into a single normalized JSON dataset.

## Inputs

- `data/raw/linux.log`
- `data/raw/ssh.log`

The repository currently stores these files with Windows-friendly casing (`Linux.log` and `SSH.log`). The parser handles that automatically.

## Output

- `data/processed/parsed_logs.json`

Each output record contains:

- `timestamp`
- `month`
- `day`
- `time`
- `host`
- `service`
- `pid`
- `message`
- `raw_line`
- `source_file`
- `line_number`

## Run

```bash
python .pi/skills/syslog-parser/parse_syslog.py
```

## Notes

- Uses only Python standard library.
- Works on Git Bash on Windows.
- Writes JSON incrementally, so it can handle large SSH logs without loading everything into memory.
