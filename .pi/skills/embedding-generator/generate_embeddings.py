#!/usr/bin/env python3
"""Generate sentence-transformer embeddings from parsed syslog messages."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

MODEL_NAME = "all-MiniLM-L6-v2"
BATCH_SIZE = 256
ROOT_DIR = Path(__file__).resolve().parents[3]
INPUT_PATH = ROOT_DIR / "data" / "processed" / "parsed_logs.json"
EMBEDDINGS_PATH = ROOT_DIR / "data" / "processed" / "embeddings.npy"
META_PATH = ROOT_DIR / "data" / "processed" / "embeddings_meta.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate embeddings from parsed syslog messages."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of matching records to embed.",
    )
    parser.add_argument(
        "--service",
        type=str,
        default=None,
        help="Only embed records for a specific service, for example: sshd",
    )
    parser.add_argument(
        "--source",
        type=str,
        default=None,
        help="Only embed records whose source_file contains this value, for example: ssh.log",
    )
    return parser.parse_args()


def iter_parsed_logs(path: Path):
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


def count_records(
    path: Path,
    service_filter: str | None,
    source_filter: str | None,
    limit: int | None,
) -> tuple[int, int, int]:
    total_records = 0
    filtered_records = 0
    selected_records = 0

    for record in iter_parsed_logs(path):
        total_records += 1
        if not matches_filter(record, service_filter, source_filter):
            continue

        message = record.get("message")
        if not isinstance(message, str) or not message.strip():
            continue

        filtered_records += 1
        if limit is None or selected_records < limit:
            selected_records += 1

    return total_records, filtered_records, selected_records


def get_embedding_dimension(model: SentenceTransformer) -> int:
    getter = getattr(model, "get_embedding_dimension", None)
    if callable(getter):
        return int(getter())
    return int(model.get_sentence_embedding_dimension())


def embed_to_npy(
    path: Path,
    model: SentenceTransformer,
    service_filter: str | None,
    source_filter: str | None,
    limit: int | None,
    output_path: Path,
    selected_records: int,
    embedding_dim: int,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    mmap = np.lib.format.open_memmap(
        output_path,
        mode="w+",
        dtype=np.float32,
        shape=(selected_records, embedding_dim),
    )

    batch_messages: list[str] = []
    write_index = 0

    for record in iter_parsed_logs(path):
        if not matches_filter(record, service_filter, source_filter):
            continue

        message = record.get("message")
        if not isinstance(message, str) or not message.strip():
            continue

        if limit is not None and write_index + len(batch_messages) >= limit:
            break

        batch_messages.append(message)

        if len(batch_messages) >= BATCH_SIZE:
            embeddings = model.encode(
                batch_messages,
                batch_size=BATCH_SIZE,
                convert_to_numpy=True,
                show_progress_bar=False,
            ).astype(np.float32)
            batch_size = len(batch_messages)
            mmap[write_index : write_index + batch_size] = embeddings
            write_index += batch_size
            batch_messages.clear()

    if batch_messages:
        embeddings = model.encode(
            batch_messages,
            batch_size=BATCH_SIZE,
            convert_to_numpy=True,
            show_progress_bar=False,
        ).astype(np.float32)
        batch_size = len(batch_messages)
        mmap[write_index : write_index + batch_size] = embeddings
        write_index += batch_size

    mmap.flush()
    del mmap

    if write_index != selected_records:
        raise RuntimeError(
            f"Embedded record count mismatch: expected {selected_records}, wrote {write_index}"
        )


def write_metadata(
    total_records: int,
    filtered_records: int,
    embedded_records: int,
    limit: int | None,
    service_filter: str | None,
    source_filter: str | None,
    embedding_dimension: int,
) -> None:
    metadata = {
        "model_name": MODEL_NAME,
        "input_path": INPUT_PATH.as_posix(),
        "embeddings_path": EMBEDDINGS_PATH.as_posix(),
        "metadata_path": META_PATH.as_posix(),
        "message_field": "message",
        "service_filter": service_filter,
        "source_filter": source_filter,
        "limit": limit,
        "total_records": total_records,
        "filtered_records": filtered_records,
        "embedded_records": embedded_records,
        "embedding_dimension": embedding_dimension,
        "dtype": "float32",
    }

    META_PATH.parent.mkdir(parents=True, exist_ok=True)
    with META_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(metadata, handle, indent=2)
        handle.write("\n")


def main() -> None:
    args = parse_args()

    if args.limit is not None and args.limit < 0:
        raise ValueError("--limit must be zero or greater")
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"Missing input file: {INPUT_PATH}")

    model = SentenceTransformer(MODEL_NAME)
    embedding_dimension = get_embedding_dimension(model)
    total_records, filtered_records, embedded_records = count_records(
        INPUT_PATH,
        args.service,
        args.source,
        args.limit,
    )

    if embedded_records == 0:
        np.save(EMBEDDINGS_PATH, np.empty((0, embedding_dimension), dtype=np.float32))
    else:
        embed_to_npy(
            path=INPUT_PATH,
            model=model,
            service_filter=args.service,
            source_filter=args.source,
            limit=args.limit,
            output_path=EMBEDDINGS_PATH,
            selected_records=embedded_records,
            embedding_dim=embedding_dimension,
        )

    write_metadata(
        total_records=total_records,
        filtered_records=filtered_records,
        embedded_records=embedded_records,
        limit=args.limit,
        service_filter=args.service,
        source_filter=args.source,
        embedding_dimension=embedding_dimension,
    )

    print(f"Total records: {total_records}")
    print(f"Total filtered records: {filtered_records}")
    print(f"Embedded records: {embedded_records}")
    print(f"Model used: {MODEL_NAME}")
    print(f"Embeddings path: {EMBEDDINGS_PATH.as_posix()}")
    print(f"Metadata path: {META_PATH.as_posix()}")


if __name__ == "__main__":
    main()
