#!/usr/bin/env bash
set -euo pipefail

report_dir="app/build/outputs/androidTest-results/connected"
diagnostics_dir="$report_dir/diagnostics"
# Never let XML from an earlier local invocation make a current run look green.
rm -rf "$report_dir"
log_file="${RUNNER_TEMP:-/tmp}/jarvis-android-instrumented.log"
emulator_info="${RUNNER_TEMP:-/tmp}/jarvis-android-emulator-info.txt"

printf '%s\n' '### Emulator pre-test diagnostics' | tee "$emulator_info"
adb devices -l 2>&1 | tee -a "$emulator_info" || true
adb shell getprop ro.build.version.release 2>&1 | sed 's/^/Android release: /' | tee -a "$emulator_info" || true
adb shell getprop ro.build.version.sdk 2>&1 | sed 's/^/Android API: /' | tee -a "$emulator_info" || true

set +e
./gradlew --no-daemon --stacktrace --console=plain connectedFullDebugAndroidTest 2>&1 | tee "$log_file"
pipeline_statuses=("${PIPESTATUS[@]}")
gradle_status=${pipeline_statuses[0]}
tee_status=${pipeline_statuses[1]}
if (( gradle_status == 0 && tee_status != 0 )); then
  gradle_status=$tee_status
fi
set -e

mkdir -p "$diagnostics_dir"
cp "$emulator_info" "$diagnostics_dir/emulator-info.txt"
cp "$log_file" "$diagnostics_dir/gradle.log"
if (( gradle_status != 0 )); then
  {
    echo '### Emulator diagnostics after test failure'
    adb devices -l 2>&1 || true
    adb shell getprop ro.build.fingerprint 2>&1 || true
    adb logcat -d -t 5000 2>&1 || true
  } > "$diagnostics_dir/logcat-on-failure.txt"
fi

set +e
python3 scripts/summarize_instrumented_results.py \
  --results-dir "$report_dir" \
  --log "$log_file" \
  --gradle-status "$gradle_status"
summary_status=$?
set -e

if (( gradle_status != 0 )); then
  exit "$gradle_status"
fi
exit "$summary_status"
