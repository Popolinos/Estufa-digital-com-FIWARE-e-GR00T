FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04
ARG GROOT_REF=main
ENV DEBIAN_FRONTEND=noninteractive NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics PYTHONUNBUFFERED=1 UV_LINK_MODE=copy
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip python3-dev git git-lfs ca-certificates curl build-essential cmake pkg-config ffmpeg libgl1 libegl1 libvulkan1 vulkan-tools libglib2.0-0 libx11-6 libxext6 libxrender1 libsm6 libgomp1 libxcb1 libxkbcommon0 libxrandr2 libxi6 && rm -rf /var/lib/apt/lists/* && python3 -m pip install --no-cache-dir uv && git lfs install --system
WORKDIR /opt/Isaac-GR00T
RUN git clone https://github.com/NVIDIA/Isaac-GR00T.git . && git checkout "$GROOT_REF" && git submodule update --init --recursive external_dependencies/SimplerEnv && git rev-parse HEAD > /opt/groot-revision.txt && git submodule status --recursive external_dependencies/SimplerEnv >> /opt/groot-revision.txt
# Official setup creates Python 3.10 island. Its renderer sanity test requires a GPU,
# which is not available during ordinary Docker build; defer it to runtime.
RUN p=gr00t/eval/sim/SimplerEnv/setup_SimplerEnv.sh; grep -q '^# Sanity check' "$p" && sed '/^# Sanity check/,$d' "$p" > "${p%.sh}_build.sh" && bash "${p%.sh}_build.sh" && rm "${p%.sh}_build.sh"
ENV PATH=/opt/Isaac-GR00T/gr00t/eval/sim/SimplerEnv/simpler_uv/.venv/bin:$PATH
RUN uv pip install --python "$(command -v python)" pyyaml flask msgpack msgpack-numpy pyzmq pytest && python -c 'from gr00t.policy.server_client import PolicyClient; from gr00t.eval.sim.SimplerEnv.simpler_env import GoogleFractalEnv'
WORKDIR /app
COPY . /app
EXPOSE 8080
CMD ["python", "-m", "robot.server"]
