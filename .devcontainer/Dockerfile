FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
ARG FLUTTER_VERSION=3.29.3
ARG ANDROID_COMMANDLINE_TOOLS=13114758
ENV ANDROID_HOME=/opt/android-sdk \
    ANDROID_SDK_ROOT=/opt/android-sdk \
    FLUTTER_ROOT=/opt/flutter \
    JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 \
    PUB_CACHE=/opt/pub-cache \
    ANDROID_AVD_HOME=/root/.android/avd \
    AVD_NAME=Pixel_8_Pro_API_35
ENV PATH="${FLUTTER_ROOT}/bin:${ANDROID_HOME}/cmdline-tools/latest/bin:${ANDROID_HOME}/platform-tools:${ANDROID_HOME}/emulator:${PATH}"

RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/ubuntu.sources \
    && apt-get -o Acquire::https::Verify-Peer=false update \
    && apt-get -o Acquire::https::Verify-Peer=false -o Acquire::Retries=3 install -y --no-install-recommends \
    ca-certificates curl git unzip xz-utils zip openjdk-17-jdk-headless \
    libglu1-mesa libgl1 libegl1 libpulse0 libnss3 libx11-6 libxcb1 \
    libxcomposite1 libxcursor1 libxi6 libxtst6 libxrandr2 libxkbcommon0 \
    libasound2t64 python3 procps && rm -rf /var/lib/apt/lists/*

RUN curl -fL --retry 3 "https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_${FLUTTER_VERSION}-stable.tar.xz" -o /tmp/flutter.tar.xz \
    && echo '8a908a5add53c1dfc2031da29e58daefd59a6d1d52fb5cb61f5ee52c73e36e15  /tmp/flutter.tar.xz' | sha256sum -c - \
    && tar -xJf /tmp/flutter.tar.xz -C /opt && rm /tmp/flutter.tar.xz \
    && git config --system --add safe.directory /opt/flutter \
    && flutter config --no-analytics --android-sdk "$ANDROID_HOME" \
    && flutter precache --android

RUN mkdir -p "$ANDROID_HOME/cmdline-tools" \
    && curl -fL --retry 3 "https://dl.google.com/android/repository/commandlinetools-linux-${ANDROID_COMMANDLINE_TOOLS}_latest.zip" -o /tmp/android-tools.zip \
    && unzip -q /tmp/android-tools.zip -d "$ANDROID_HOME/cmdline-tools" \
    && mv "$ANDROID_HOME/cmdline-tools/cmdline-tools" "$ANDROID_HOME/cmdline-tools/latest" \
    && rm /tmp/android-tools.zip \
    && yes | sdkmanager --licenses >/dev/null
RUN sdkmanager "platform-tools" "emulator" "platforms;android-35" "build-tools;35.0.0" "ndk;27.0.12077973" "system-images;android-35;google_apis;x86_64"

RUN apt-get update && apt-get install -y --no-install-recommends libpng16-16t64 libxkbfile1 \
    && rm -rf /var/lib/apt/lists/*
RUN sdkmanager "build-tools;34.0.0" "cmake;3.22.1"
RUN apt-get update && apt-get install -y --no-install-recommends \
    gnupg flex bison build-essential zlib1g-dev libc6-dev-i386 libx11-dev \
    lib32z1-dev libgl1-mesa-dev libxml2-utils xsltproc fontconfig rsync bc libssl-dev \
    && rm -rf /var/lib/apt/lists/*
ENV LANG=C.UTF-8

WORKDIR /workspaces/CausalityFlinger
CMD ["sleep", "infinity"]
