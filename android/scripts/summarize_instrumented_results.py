#!/usr/bin/env python3
"""Summarize AndroidTest XML and fail closed when the expected tests did not run."""
from __future__ import annotations

import argparse
import glob
import os
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

EXPECTED_TESTS = {
    "emulatorReplaysScreenSyntheticMicrophoneAsrTtsAndSeparatePlayerConfirmation",
    "emulatorHonorsSimulatedMicrophonePermissionDenial",
}


def _message(problem: ET.Element) -> str:
    message = problem.get("message", "").strip()
    detail = next((line.strip() for line in (problem.text or "").splitlines() if line.strip()), "")
    if detail and detail != message:
        message = f"{message} — {detail}" if message else detail
    return message.replace("\r", " ").replace("\n", " ")[:700]


def _annotation(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def summarize(results_dir: Path, log_path: Path, gradle_status: int) -> tuple[str, int, list[str]]:
    xml_paths = sorted(Path(path) for path in glob.glob(str(results_dir / "**" / "*.xml"), recursive=True))
    cases: list[tuple[str, ET.Element | None, ET.Element | None]] = []
    parse_errors: list[str] = []
    for path in xml_paths:
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as exc:
            parse_errors.append(f"{path}: {exc}")
            continue
        for case in root.iter("testcase"):
            problem = case.find("failure")
            if problem is None:
                problem = case.find("error")
            skipped = case.find("skipped")
            cases.append((case.get("name", "(unnamed)"), problem, skipped))

    failed = [(name, problem) for name, problem, _ in cases if problem is not None]
    skipped = [name for name, _, marker in cases if marker is not None]
    observed = {name for name, _, _ in cases}
    missing = sorted(EXPECTED_TESTS - observed)

    lines = ["### Instrumented Android media simulator"]
    lines.append(
        f"JUnit XML files: {len(xml_paths)}; test cases: {len(cases)}; "
        f"failures/errors: {len(failed)}; skipped: {len(skipped)}."
    )
    annotations: list[str] = []
    if not xml_paths:
        lines.append("No AndroidTest JUnit XML was produced; Gradle may have failed before instrumentation started.")
        try:
            tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]
            if tail:
                lines.extend(["```text", "\n".join(tail)[-7000:], "```"])
        except OSError:
            pass
    if parse_errors:
        lines.append("#### Unreadable JUnit reports")
        lines.extend(f"- `{path}`" for path in parse_errors)
        annotations.extend(f"Could not parse AndroidTest report: {path}" for path in parse_errors)
    if missing:
        lines.append("#### Expected tests not observed")
        lines.extend(f"- `{name}`" for name in missing)
        annotations.extend(f"Expected instrumented test did not run: {name}" for name in missing)
    if failed:
        lines.append("#### Failed cases")
        for name, problem in failed:
            detail = _message(problem) if problem is not None else ""
            lines.append(f"- `{name}` — {detail}")
            annotations.append(f"{name}: {detail}")
    if skipped:
        lines.append("#### Skipped cases")
        lines.extend(f"- `{name}`" for name in skipped)
        annotations.extend(f"Instrumented test unexpectedly skipped: {name}" for name in skipped)

    is_invalid_report = not xml_paths or bool(parse_errors) or bool(missing) or bool(failed) or bool(skipped)
    status = gradle_status or (1 if is_invalid_report else 0)
    if gradle_status and not annotations:
        annotations.append(f"Gradle exited with status {gradle_status}; inspect the diagnostics artifact.")
    return "\n".join(lines) + "\n", status, annotations


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--gradle-status", type=int, required=True)
    args = parser.parse_args()

    text, status, annotations = summarize(args.results_dir, args.log, args.gradle_status)
    print(text, end="")
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write(text)
    for annotation in annotations:
        print(f"::error title=Instrumented Android test diagnostics::{_annotation(annotation)}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
