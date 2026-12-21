# JARVIS Android 0.105.22 — servidor integrado (experimental)

- Adds Chaquopy Python 3.11 runtime and packages the Python backend, web interface, and skills into the APK for arm64 Android devices.
- Adds a foreground service started by the user from **Servidor → Iniciar neste app**; the API binds only to `127.0.0.1:8000` and a readiness check waits before opening the WebView.
- Stores extracted code and user data in the app's private files directory. The archive is replaced when its embedded source hash changes, while `storage/` is retained between app updates.
- Shows a persistent notification while the local server runs. It can be stopped by Android Force stop; the Android System UI owns foreground-service controls.
- Keeps external HTTPS/private-network backend connection support and documents Termux as an optional fallback.
- Restricts embedded host network/install operations by setting `JARVIS_HOST_REDE=0` and `JARVIS_HOST_INSTALAR=0`.
- Adds `server.pydantic_compat`, a tested Pydantic 1 API adapter for the small v2 surface this backend uses; desktop continues to use declared Pydantic 2.
- Leaves GitHub App vault/secrets encryption unavailable on Android because Chaquopy cannot build the current Rust/libsodium native crypto dependencies; the backend imports without them and returns an explicit feature error. Desktop dependencies and behavior remain unchanged.
- Omits Pillow, pytesseract, python-pptx and ReportLab because the Android wheels/runtime components are not available in this build. Therefore visual game-layout analysis, OCR, PPTX read/write and PDF generation are unavailable in the Android backend. Text PDF reading via pypdf is included.
- Bumps Android `versionCode` to 18 and `versionName` to `0.105.22-auto-update`.
- Expected trade-off: larger APK and app-private extraction storage; running backend/AI consumes battery. Python wheels, app startup, API feature compatibility and foreground-service lifecycle still require CI and physical Galaxy A34 testing. Do not treat this as tested or stable until both pass.
