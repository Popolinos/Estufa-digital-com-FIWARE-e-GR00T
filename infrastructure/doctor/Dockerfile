FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04
RUN apt-get update && apt-get install -y --no-install-recommends \
    vulkan-tools libvulkan1 python3 libgl1 libegl1 libx11-6 libxext6 \
    libxrender1 libsm6 libxcb1 libxkbcommon0 libxrandr2 libxi6 \
    && rm -rf /var/lib/apt/lists/*
COPY doctor.sh /doctor.sh
CMD ["/bin/sh","/doctor.sh"]
