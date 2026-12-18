# JARVIS Android 0.105.21

- Adds a **Neste celular** server option for a backend started separately in Termux; new installs default to `http://127.0.0.1:8000`.
- Allows HTTP loopback (`localhost`, `127.0.0.1`, `::1`) while continuing to restrict other HTTP URLs to private/local hosts; HTTPS remains supported.
- Clarifies in the connection dialog that the APK is a client and that GitHub/Drive files do not run the backend.
- Documents the experimental Termux/proot setup, recovery after uninstall, and the limits around Drive sync and PC-only skills.
- Bumps Android `versionCode` to 17 and `versionName` to `0.105.21-auto-update`.
- Termux backend startup and compatibility have **not yet been tested on the Galaxy A34**; the Android APK does not bundle Termux or start the Python server automatically.
