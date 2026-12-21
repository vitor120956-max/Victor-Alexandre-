# Android development container

This repository includes a VS Code Dev Container with the tools needed to develop and validate JARVIS:

- Node.js 22 and npm, with project dependencies installed by the container bootstrap
- Python 3.11 and the repository's development requirements
- OpenJDK 17 (JDK, including `javac`)
- Android SDK platform 35, build-tools 35.0.0, and platform-tools
- Gradle caches persisted in a named Docker volume

## Start the container

1. Install Docker Desktop or Docker Engine and the VS Code **Dev Containers** extension.
2. Open the repository in VS Code and run **Dev Containers: Reopen in Container**.
3. Wait for the image to build. The first build downloads the JDK/SDK dependencies and needs an internet connection.
4. In the container terminal, verify the toolchain:

   ```sh
   java -version
   javac -version
   python3.11 --version
   sdkmanager --list_installed
   ```

The container installs the SDK licenses and packages matching `.github/workflows/build-android-apk.yml`, then bootstraps npm and Python development dependencies. It does not copy credentials or local `.env` files into the Docker build context. Do not put signing keystores or passwords in the image.

VS Code's **Terminal → Run Task** menu includes shortcuts for Android APK builds, web tests, Python tests, and rebuilding the embedded web interface.

## Build the debug APK

From the repository root:

```sh
cd android
./gradlew --no-daemon assembleDebug
```

The Android project has `full` and `bankSafe` flavors, so Gradle produces both debug APKs under:

```text
android/app/build/outputs/apk/full/debug/app-full-debug.apk
android/app/build/outputs/apk/bankSafe/debug/app-bankSafe-debug.apk
```

The build container can compile APKs; it does not automatically install them on a phone. Device installation/testing still requires an Android device or emulator connected to the environment that runs the container.

## Notes

- This is a development environment, not a JDK bundled into the JARVIS Android app. Android's ART runs the compiled app; `javac` and Gradle are build-time tools.
- The current coding sandbox has no Docker daemon, Java installation, or mounted JDK. Adding these files makes the toolchain reproducible when the repository is opened in a Dev Container; it does not grant this sandbox access to a separate Jarvis PC or phone.
- To build release APKs, configure signing secrets securely outside the repository and follow the Android release workflow. Never commit a keystore, password, or `.env` file.
