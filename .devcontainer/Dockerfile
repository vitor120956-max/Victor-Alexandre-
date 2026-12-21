FROM mcr.microsoft.com/devcontainers/javascript-node:1-22-bookworm

ARG ANDROID_COMMANDLINE_TOOLS_VERSION=11076708
ENV ANDROID_HOME=/opt/android-sdk \
    ANDROID_SDK_ROOT=/opt/android-sdk \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    PATH=/opt/android-sdk/cmdline-tools/latest/bin:/opt/android-sdk/platform-tools:/usr/lib/jvm/java-17-openjdk-amd64/bin:${PATH}

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        curl \
        openjdk-17-jdk-headless \
        python3.11 \
        python3.11-venv \
        python3-pip \
        unzip \
    && rm -rf /var/lib/apt/lists/*

# Install the Android SDK packages used by .github/workflows/build-android-apk.yml.
RUN set -eux; \
    mkdir -p "${ANDROID_SDK_ROOT}/cmdline-tools" /tmp/android-cli; \
    curl --fail --location --retry 3 \
      "https://dl.google.com/android/repository/commandlinetools-linux-${ANDROID_COMMANDLINE_TOOLS_VERSION}_latest.zip" \
      --output /tmp/android-command-line-tools.zip; \
    unzip -q /tmp/android-command-line-tools.zip -d /tmp/android-cli; \
    mv /tmp/android-cli/cmdline-tools "${ANDROID_SDK_ROOT}/cmdline-tools/latest"; \
    yes | sdkmanager --sdk_root="${ANDROID_SDK_ROOT}" --licenses >/dev/null; \
    sdkmanager --sdk_root="${ANDROID_SDK_ROOT}" \
      "platform-tools" \
      "platforms;android-35" \
      "build-tools;35.0.0"; \
    chown -R vscode:vscode "${ANDROID_SDK_ROOT}"; \
    rm -rf /tmp/android-cli /tmp/android-command-line-tools.zip
