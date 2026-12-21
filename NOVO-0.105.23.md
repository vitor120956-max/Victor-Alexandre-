# JARVIS Android 0.105.23 — edição compatível com apps financeiros

- Adds a signed `bankSafe` APK flavor with the same app ID/signing identity but without the Accessibility service, broad installed-app/usage visibility, package install/delete permissions, or local foreground Python server component.
- The full APK remains available with those optional capabilities; the bankSafe edition connects only to an external JARVIS backend, so local mode and Accessibility-based game/app automation are unavailable there.
- BankSafe skips automatic APK update prompts; users must manually choose the bankSafe artifact for future updates so the full APK cannot silently be offered as its successor.
- The full edition now tries to recognize finance apps from the foreground window's app label/package; on a match, it ends the accessibility session, stops the local backend, and asks Android to disable the Accessibility service. Android does not let JARVIS re-enable that service automatically after the user exits the bank; the user must turn it back on manually. Name matching is heuristic and is not a complete/verified list of financial apps.
- Both APKs share the application ID: installing bankSafe over full replaces the active variant and preserves app data, rather than installing a second JARVIS side by side. Switch back to full by installing the matching full APK.
- This is a capability-reduced, transparent build, not a stealth mechanism. A bank can still block the JARVIS package by its own policy; no app can force a bank to allow it.
- Increments Android `versionCode` to 19 and `versionName` to `0.105.23-auto-update`.
- Build and manifest-merge checks are required before publishing; physical testing with the user's bank app is still required and cannot be claimed in advance.
