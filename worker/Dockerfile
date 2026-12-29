# Same setup as setup.sh, as an image: models download at first start (kept out of the image).
# docker build -t m2a-h3-worker worker/ && docker run --gpus all -p 127.0.0.1:8188:8188 -v m2a-models:/root/ComfyUI/models m2a-h3-worker
FROM pytorch/pytorch:2.7.1-cuda12.8-cudnn9-runtime
RUN apt-get update && apt-get install -y --no-install-recommends git curl ffmpeg && rm -rf /var/lib/apt/lists/* \
 && git clone --depth 1 https://github.com/comfyanonymous/ComfyUI /root/ComfyUI \
 && pip install --no-cache-dir -r /root/ComfyUI/requirements.txt
COPY setup.sh /setup.sh
EXPOSE 8188
ENV COMFY_BIND=0.0.0.0
CMD ["bash", "/setup.sh"]
