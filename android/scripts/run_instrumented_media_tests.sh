#!/usr/bin/env bash
set -uo pipefail

log_file="${RUNNER_TEMP:-/tmp}/jarvis-android-instrumented.log"
set +e
./gradlew --no-daemon --stacktrace --console=plain connectedFullDebugAndroidTest 2>&1 | tee "$log_file"
gradle_status=${PIPESTATUS[0]}
set -e

python3 - "$log_file" "$gradle_status" <<'PY'
import glob
import os
import sys
import xml.etree.ElementTree as ET

log_path, status = sys.argv[1], int(sys.argv[2])
result_files = sorted(glob.glob("app/build/outputs/androidTest-results/connected/**/*.xml", recursive=True))
cases = []
for path in result_files:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        continue
    for case in root.iter("testcase"):
        problem = case.find("failure")
        if problem is None:
            problem = case.find("error")
        cases.append((case, problem, path))

summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
lines = ["### Instrumented Android media simulator"]
if result_files:
    failed = [(case, problem, path) for case, problem, path in cases if problem is not None]
    skipped = sum(1 for case, _, _ in cases if case.find("skipped") is not None)
    lines.append(f"JUnit XML files: {len(result_files)}; test cases: {len(cases)}; failures/errors: {len(failed)}; skipped: {skipped}.")
    if failed:
        lines.append("#### Failed cases")
        for case, problem, _ in failed:
            name = f"{case.get('classname', '')}.{case.get('name', '')}"
            message = problem.get("message", "") or (problem.text or "").strip().splitlines()[0:1]
            if isinstance(message, list):
                message = " ".join(message)
            message = str(message).replace("|", "\\|").replace("\n", " ")[:700]
            lines.append(f"- `{name}` — {message}")
            annotation = f"{name}: {message}".replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            print(f"::error title=Instrumented Android test failed::{annotation}")
else:
    lines.append("No AndroidTest JUnit XML was produced; Gradle may have failed before instrumentation started.")
    try:
        with open(log_path, encoding="utf-8", errors="replace") as log:
            tail = log.readlines()[-40:]
        lines.extend(["```text", "".join(tail).strip()[-7000:], "```"])
    except OSError:
        pass

if status != 0 and not any(problem is not None for _, problem, _ in cases):
    print(f"::error title=Instrumented Android run failed::Gradle exited with status {status}; inspect the Step Summary above for emulator/build diagnostics.")

text = "\n".join(lines) + "\n"
print(text, end="")
if summary_path:
    with open(summary_path, "a", encoding="utf-8") as summary:
        summary.write(text)
PY

exit "$gradle_status"
