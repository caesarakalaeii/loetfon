FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl xz-utils iproute2 dnsmasq-base python3-pytest \
      libglib2.0-0t64 libpixman-1-0 libslirp0 libsdl2-2.0-0 libgcrypt20 \
    && rm -rf /var/lib/apt/lists/*
ARG QEMU=esp_develop_9.2.2_20261109
ARG QEMU_SHA256=fbc3bffa9fa71192847969a627a584aabe2e86d85bed4902a096ff06c2b8a815
RUN curl -sfLo /tmp/qemu.tar.xz "https://github.com/espressif/qemu/releases/download/esp-develop-9.2.2-20261109/qemu-xtensa-softmmu-${QEMU}-x86_64-linux-gnu.tar.xz" \
    && echo "$QEMU_SHA256  /tmp/qemu.tar.xz" | sha256sum -c \
    && tar -xf /tmp/qemu.tar.xz -C /opt && rm /tmp/qemu.tar.xz \
    && ! ldd /opt/qemu/bin/qemu-system-xtensa | grep "not found"
ENV PATH=/opt/qemu/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY network.sh /network.sh
CMD ["/network.sh"]
