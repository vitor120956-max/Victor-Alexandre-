# JARVIS Maker Lab — primeiro protótipo

- Adds `/maker`, a browser-only robot face simulator with demo expressions, lamp states, a bounded servo slider, and a simulated beep.
- Adds AI-assisted drafts for a self-contained HTML page or an ESP32 DevKit V1 Arduino sketch. Generated output can be downloaded, but the app does not compile, execute, flash, publish, or send it to hardware.
- The HTML preview runs in a sandboxed iframe with a restrictive CSP that blocks network access and forms.
- Documents a starter parts list and electrical safety notes for a future ESP32/OLED/LED/buzzer/servo build.
- Physical robot communication remains unimplemented and untested; the starter hardware build and network bridge are future work. See `docs/MAKER-LAB-JARVIS.md`.
