#!/usr/bin/env python3
"""Generate a structured anomaly report from ensemble output."""

from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

MODEL_NAME = "gpt-4o-mini"
TOP_K = 20
ROOT_DIR = Path(__file__).resolve().parents[3]
INPUT_PATH = ROOT_DIR / "data" / "output" / "anomaly.json"
REPORT_JSON_PATH = ROOT_DIR / "data" / "output" / "report.json"
REPORT_MD_PATH = ROOT_DIR / "data" / "output" / "report.md"

ALLOWED_SEVERITIES = {"low", "medium", "high"}
ALLOWED_ATTACKS = {"brute force", "authentication abuse", "reconnaissance", "unknown"}

SYSTEM_PROMPT = """You are a cybersecurity analyst writing concise incident triage notes for SSH and authentication anomalies.
Return valid JSON only.
Use this exact shape:
{
  \"anomalies\": [
    {
      \"line_number\": 123,
      \"severity\": \"low|medium|high\",
      \"possible_attack\": \"brute force|authentication abuse|reconnaissance|unknown\",
      \"explanation\": \"short explanation\",
      \"recommendation\": \"practical remediation advice\"
    }
  ]
}
Rules:
- Keep the same number of anomalies and the same line_number values as the input.
- Base judgments on the grouped log message text, occurrence count, and anomaly score.
- Use \"reconnaissance\" for probing, reverse mapping checks, or scan-like behavior.
- Use \"brute force\" for repeated failed password attempts or invalid users.
- Use \"authentication abuse\" for suspicious successful logins, credential misuse, or auth failures suggesting misuse.
- If unclear, use \"unknown\".
- Keep explanation and recommendation concise and specific.
"""


def load_input(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def select_top_anomalies(data: dict, limit: int) -> list[dict]:
    return list(data.get("top_anomalies", []))[:limit]


def group_anomalies(anomalies: list[dict]) -> list[dict]:
    grouped: dict[str, dict] = {}

    for anomaly in anomalies:
        message = str(anomaly.get("message", "")).strip()
        if not message:
            continue

        score = float(anomaly.get("final_score", 0.0))
        existing = grouped.get(message)
        if existing is None:
            grouped[message] = {
                "line_number": anomaly.get("line_number"),
                "source_file": anomaly.get("source_file"),
                "message": message,
                "occurrences": 1,
                "highest_score": score,
            }
            continue

        existing["occurrences"] += 1
        if score > existing["highest_score"]:
            existing["highest_score"] = score
            existing["line_number"] = anomaly.get("line_number")
            existing["source_file"] = anomaly.get("source_file")

    return sorted(
        grouped.values(),
        key=lambda item: (item["highest_score"], item["occurrences"], item["message"]),
        reverse=True,
    )


def build_payload(anomalies: list[dict]) -> dict:
    return {
        "anomalies": [
            {
                "line_number": item["line_number"],
                "source_file": item.get("source_file"),
                "message": item["message"],
                "occurrences": item["occurrences"],
                "highest_score": item["highest_score"],
            }
            for item in anomalies
        ]
    }


def call_openai(client: OpenAI, anomalies: list[dict]) -> list[dict]:
    payload = build_payload(anomalies)
    response = client.chat.completions.create(
        model=MODEL_NAME,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Analyze these grouped syslog anomalies and return JSON only.\n"
                    + json.dumps(payload, ensure_ascii=False, indent=2)
                ),
            },
        ],
    )
    content = response.choices[0].message.content or "{}"
    return json.loads(content).get("anomalies", [])


def sanitize_text(value: object, fallback: str) -> str:
    if isinstance(value, str):
        text = value.strip()
        if text:
            return text
    return fallback


def normalize_choice(value: object, allowed: set[str], fallback: str) -> str:
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in allowed:
            return normalized
    return fallback


def merge_results(source_anomalies: list[dict], model_results: list[dict]) -> list[dict]:
    by_line_number = {}
    for item in model_results:
        line_number = item.get("line_number")
        if isinstance(line_number, int):
            by_line_number[line_number] = item

    merged = []
    for anomaly in source_anomalies:
        generated = by_line_number.get(anomaly["line_number"], {})
        merged.append(
            {
                "line_number": anomaly["line_number"],
                "source_file": anomaly.get("source_file"),
                "message": anomaly["message"],
                "occurrences": int(anomaly["occurrences"]),
                "highest_score": float(anomaly["highest_score"]),
                "severity": normalize_choice(generated.get("severity"), ALLOWED_SEVERITIES, "medium"),
                "possible_attack": normalize_choice(
                    generated.get("possible_attack"),
                    ALLOWED_ATTACKS,
                    "unknown",
                ),
                "explanation": sanitize_text(
                    generated.get("explanation"),
                    "Suspicious SSH or authentication event requiring analyst review.",
                ),
                "recommendation": sanitize_text(
                    generated.get("recommendation"),
                    "Review the source IP, related authentication history, and strengthen SSH access controls.",
                ),
            }
        )
    return merged


def build_threat_summary(anomalies: list[dict]) -> dict:
    brute_force_items = []
    auth_failure_items = []
    reconnaissance_items = []

    for item in anomalies:
        message = item["message"].casefold()
        occurrences = item["occurrences"]
        attack = item["possible_attack"]

        if attack == "brute force" or "invalid user" in message or "failed password" in message:
            brute_force_items.append((item["message"], occurrences))

        if (
            "authentication failure" in message
            or "failed password" in message
            or attack == "authentication abuse"
        ):
            auth_failure_items.append((item["message"], occurrences))

        if (
            attack == "reconnaissance"
            or "possible break-in attempt" in message
            or "reverse mapping" in message
        ):
            reconnaissance_items.append((item["message"], occurrences))

    def to_summary(items: list[tuple[str, int]]) -> dict:
        return {
            "unique_anomalies": len(items),
            "total_occurrences": sum(count for _, count in items),
            "examples": [message for message, _ in items[:3]],
        }

    return {
        "brute_force_attempts": to_summary(brute_force_items),
        "authentication_failures": to_summary(auth_failure_items),
        "possible_reconnaissance_activity": to_summary(reconnaissance_items),
    }


def build_summary(raw_top_anomalies: list[dict], grouped_anomalies: list[dict]) -> dict:
    severity_counts = Counter(item["severity"] for item in grouped_anomalies)
    attack_counts = Counter(item["possible_attack"] for item in grouped_anomalies)
    recommendations = []
    for item in grouped_anomalies:
        recommendation = item["recommendation"]
        if recommendation not in recommendations:
            recommendations.append(recommendation)

    return {
        "input_top_anomalies": len(raw_top_anomalies),
        "unique_anomalies": len(grouped_anomalies),
        "grouped_duplicates": len(raw_top_anomalies) - len(grouped_anomalies),
        "severity_counts": dict(severity_counts),
        "possible_attack_counts": dict(attack_counts),
        "highest_score": max((item["highest_score"] for item in grouped_anomalies), default=0.0),
        "unique_recommendations": recommendations,
        "threat_summary": build_threat_summary(grouped_anomalies),
    }


def write_report_json(anomalies: list[dict], summary: dict) -> None:
    output = {
        "model": MODEL_NAME,
        "input_path": INPUT_PATH.as_posix(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "anomalies": anomalies,
    }

    REPORT_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_JSON_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(output, handle, indent=2, ensure_ascii=False)
        handle.write("\n")


def build_markdown(summary: dict, anomalies: list[dict]) -> str:
    threat_summary = summary["threat_summary"]
    lines = [
        "# Syslog Anomaly Report",
        "",
        "## Summary",
        "",
        f"- Input top anomalies: {summary['input_top_anomalies']}",
        f"- Unique anomalies reported: {summary['unique_anomalies']}",
        f"- Grouped duplicate events: {summary['grouped_duplicates']}",
        f"- Highest score: {summary['highest_score']:.4f}",
        f"- Severity counts: {json.dumps(summary['severity_counts'], ensure_ascii=False)}",
        f"- Possible attack counts: {json.dumps(summary['possible_attack_counts'], ensure_ascii=False)}",
        "",
        "## Threat Summary",
        "",
        (
            "- Brute force attempts: "
            f"{threat_summary['brute_force_attempts']['unique_anomalies']} grouped anomalies, "
            f"{threat_summary['brute_force_attempts']['total_occurrences']} total occurrences"
        ),
        (
            "- Authentication failures: "
            f"{threat_summary['authentication_failures']['unique_anomalies']} grouped anomalies, "
            f"{threat_summary['authentication_failures']['total_occurrences']} total occurrences"
        ),
        (
            "- Possible reconnaissance activity: "
            f"{threat_summary['possible_reconnaissance_activity']['unique_anomalies']} grouped anomalies, "
            f"{threat_summary['possible_reconnaissance_activity']['total_occurrences']} total occurrences"
        ),
        "",
        "## Top Anomalies",
        "",
    ]

    for index, item in enumerate(anomalies, start=1):
        lines.extend(
            [
                f"### {index}. Line {item['line_number']} ({item['severity']})",
                "",
                f"- Source: `{item.get('source_file', '')}`",
                f"- Occurrences: `{item['occurrences']}`",
                f"- Highest score: `{item['highest_score']:.4f}`",
                f"- Possible attack: `{item['possible_attack']}`",
                f"- Message: {item['message']}",
                f"- Explanation: {item['explanation']}",
                f"- Recommendation: {item['recommendation']}",
                "",
            ]
        )

    lines.extend(["## Recommendations", ""])
    for recommendation in summary["unique_recommendations"]:
        lines.append(f"- {recommendation}")

    lines.append("")
    return "\n".join(lines)


def write_report_markdown(content: str) -> None:
    REPORT_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_MD_PATH.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def main() -> None:
    load_dotenv()

    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"Missing input file: {INPUT_PATH}")

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY is not set")

    client = OpenAI(api_key=api_key)
    anomaly_data = load_input(INPUT_PATH)
    top_anomalies = select_top_anomalies(anomaly_data, TOP_K)
    grouped_anomalies = group_anomalies(top_anomalies)
    model_results = call_openai(client, grouped_anomalies)
    enriched_anomalies = merge_results(grouped_anomalies, model_results)
    summary = build_summary(top_anomalies, enriched_anomalies)

    write_report_json(enriched_anomalies, summary)
    write_report_markdown(build_markdown(summary, enriched_anomalies))

    print(f"Input top anomalies: {len(top_anomalies)}")
    print(f"Unique anomalies reported: {len(enriched_anomalies)}")
    print(f"Model used: {MODEL_NAME}")
    print(f"JSON report: {REPORT_JSON_PATH.as_posix()}")
    print(f"Markdown report: {REPORT_MD_PATH.as_posix()}")


if __name__ == "__main__":
    main()
