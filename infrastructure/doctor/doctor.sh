#!/bin/sh
set -eu
nvidia-smi
python3 - <<'CUDA'
import ctypes
lib = ctypes.CDLL('libcuda.so.1')
count = ctypes.c_int()
assert lib.cuInit(0) == 0, 'CUDA initialization failed'
assert lib.cuDeviceGetCount(ctypes.byref(count)) == 0 and count.value > 0, 'No CUDA device'
print(f'CUDA driver initialized: {count.value} device(s)')
CUDA
export XDG_RUNTIME_DIR=/tmp/vulkan-runtime
mkdir -p "$XDG_RUNTIME_DIR"; chmod 700 "$XDG_RUNTIME_DIR"
vulkaninfo --summary > /tmp/vulkan-summary.txt
cat /tmp/vulkan-summary.txt
grep -Eiq 'vendorID[[:space:]]*=[[:space:]]*0x10de' /tmp/vulkan-summary.txt || { echo 'No NVIDIA Vulkan physical device'; exit 1; }
echo 'NVIDIA device and Vulkan ICD visible; actual SAPIEN rendering requires baseline smoke test'
