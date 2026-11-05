FROM nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04

ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-venv python3-dev git ffmpeg libgl1 libglib2.0-0 build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /venv
ENV PATH=/venv/bin:$PATH

# PyTorch CUDA 12.8 (compatible RTX 20xx à 50xx)
RUN pip install --upgrade pip \
    && pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128

ARG COMFYUI_VERSION=v0.44.0
RUN git clone --depth 1 --branch ${COMFYUI_VERSION} https://github.com/comfyanonymous/ComfyUI /opt/ComfyUI \
    && pip install -r /opt/ComfyUI/requirements.txt

WORKDIR /opt/ComfyUI
EXPOSE 8188
# Ajoute "--lowvram" dans COMFY_ARGS si ta carte a 8 Go ou moins
ENV COMFY_ARGS=""
CMD python main.py --listen 0.0.0.0 --port 8188 $COMFY_ARGS
