"""Fail-closed reporting contracts for the Android emulator workflow."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REPORTER = ROOT / "android/scripts/summarize_instrumented_results.py"
EXPECTED = (
    "emulatorReplaysScreenSyntheticMicrophoneAsrTtsAndSeparatePlayerConfirmation",
    "emulatorHonorsSimulatedMicrophonePermissionDenial",
)


def _run_reporter(tmp_path: Path, xml: str | None, gradle_status: int = 0):
    reports = tmp_path / "reports"
    reports.mkdir()
    if xml is not None:
        (reports / "TEST-media.xml").write_text(xml, encoding="utf-8")
    log = tmp_path / "gradle.log"
    log.write_text("Gradle test log", encoding="utf-8")
    summary = tmp_path / "step-summary.md"
    env = os.environ.copy()
    env["GITHUB_STEP_SUMMARY"] = str(summary)
    result = subprocess.run(
        [sys.executable, str(REPORTER), "--results-dir", str(reports), "--log", str(log), "--gradle-status", str(gradle_status)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    return result, summary.read_text(encoding="utf-8") if summary.exists() else ""


def _junit(*cases: str) -> str:
    return f'<testsuites><testsuite name="media">{"".join(cases)}</testsuite></testsuites>'


def _case(name: str, outcome: str = "") -> str:
    return f'<testcase classname="MediaRouteSimulatorInstrumentedTest" name="{name}">{outcome}</testcase>'


def test_android_reporter_passes_only_when_both_expected_tests_were_reported(tmp_path: Path):
    xml = _junit(*(_case(name) for name in EXPECTED))
    result, summary = _run_reporter(tmp_path, xml)
    assert result.returncode == 0
    assert "test cases: 2" in summary
    assert "failures/errors: 0" in summary
    assert "::error" not in result.stdout


def test_android_reporter_fails_closed_when_gradle_says_success_but_reports_are_missing(tmp_path: Path):
    result, summary = _run_reporter(tmp_path, None)
    assert result.returncode != 0
    assert "No AndroidTest JUnit XML was produced" in summary
    assert "Gradle test log" in summary


def test_android_reporter_fails_if_an_expected_test_never_ran(tmp_path: Path):
    result, summary = _run_reporter(tmp_path, _junit(_case(EXPECTED[0])))
    assert result.returncode != 0
    assert EXPECTED[1] in summary
    assert "Expected instrumented test did not run" in result.stdout


def test_android_reporter_preserves_failure_detail_and_nonzero_status(tmp_path: Path):
    failure = '<failure message="button outside viewport">androidx.test.espresso.PerformException</failure>'
    xml = _junit(_case(EXPECTED[0], failure), _case(EXPECTED[1]))
    result, summary = _run_reporter(tmp_path, xml)
    assert result.returncode != 0
    assert "button outside viewport" in summary
    assert "PerformException" in result.stdout
