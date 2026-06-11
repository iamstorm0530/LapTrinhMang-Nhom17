#!/usr/bin/env python3
"""Parse Topic 04 syslog files into normalized JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
RAW_DIR = ROOT_DIR / "data" / "raw"
OUTPUT_PATH = ROOT_DIR / "data" / "processed" / "parsed_logs.json"

INPUTS = [
    (RAW_DIR / "linux.log", "data/raw/linux.log"),
    (RAW_DIR / "ssh.log", "data/raw/ssh.log"),
]

SYSLOG_PATTERN = re.compile(
    r"^(?P<month>[A-Z][a-z]{2})\s+"
    r"(?P<day>\d{1,2})\s+"
    r"(?P<time>\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+"
    r"(?P<service>[^:\s]+)"
    r"(?:\[(?P<pid>\d+)\])?"
    r":\s?(?P<message>.*)$"
)

FALLBACK_PATTERN = re.compile(
    r"^(?P<month>[A-Z][a-z]{2})\s+"
    r"(?P<day>\d{1,2})\s+"
    r"(?P<time>\d{2}:\d{2}:\d{2})\s+"
    r"(?P<host>\S+)\s+"
    r"(?P<service>\S+)\s*"
    r"(?P<message>.*)$"
)


def resolve_input_path(preferred_path: Path) -> Path:
    if preferred_path.exists():
        return preferred_path

    if not preferred_path.parent.exists():
        raise FileNotFoundError(f"Missing input directory: {preferred_path.parent}")

    target_name = preferred_path.name.casefold()
    for candidate in preferred_path.parent.iterdir():
        if candidate.name.casefold() == target_name:
            return candidate

    raise FileNotFoundError(f"Could not find input file: {preferred_path}")


def build_record(data: dict, source_file: str, line_number: int, raw_line: str) -> dict:
    pid = data.get("pid")
    return {
        "timestamp": f"{data['month']} {int(data['day']):02d} {data['time']}",
        "month": data["month"],
        "day": int(data["day"]),
        "time": data["time"],
        "host": data["host"],
        "service": data["service"],
        "pid": int(pid) if pid is not None else None,
        "message": data["message"],
        "raw_line": raw_line,
        "source_file": source_file,
        "line_number": line_number,
    }


def normalize_line(line: str, source_file: str, line_number: int) -> dict:
    text = line.rstrip("\r\n")

    match = SYSLOG_PATTERN.match(text)
    if match:
        return build_record(match.groupdict(), source_file, line_number, text)

    fallback_match = FALLBACK_PATTERN.match(text)
    if fallback_match:
        data = fallback_match.groupdict()
        data["pid"] = None
        return build_record(data, source_file, line_number, text)

    return {
        "timestamp": None,
        "month": None,
        "day": None,
        "time": None,
        "host": None,
        "service": None,
        "pid": None,
        "message": text,
        "raw_line": text,
        "source_file": source_file,
        "line_number": line_number,
    }


def parse_file(input_path: Path, source_file: str, output_handle, first_record: bool) -> tuple[bool, int]:
    line_count = 0

    with input_path.open("r", encoding="utf-8", errors="replace") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            record = normalize_line(line, source_file, line_number)
            if not first_record:
                output_handle.write(",\n")
            json.dump(record, output_handle, ensure_ascii=False)
            first_record = False
            line_count += 1

    return first_record, line_count


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    total_records = 0
    resolved_inputs = []
    for preferred_path, logical_source in INPUTS:
        resolved_inputs.append((resolve_input_path(preferred_path), logical_source))

    with OUTPUT_PATH.open("w", encoding="utf-8", newline="\n") as output_handle:
        output_handle.write("[\n")
        first_record = True

        for input_path, source_file in resolved_inputs:
            first_record, count = parse_file(input_path, source_file, output_handle, first_record)
            total_records += count

        output_handle.write("\n]\n")

    print(f"Wrote {total_records} records to {OUTPUT_PATH.as_posix()}")


if __name__ == "__main__":
    main()
