FROM python:3.12-slim-bookworm
ENV PIP_NO_CACHE_DIR=1 PYTHONUNBUFFERED=1 HF_HOME=/models
RUN pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu \
    && pip install diffusers==0.34.0 transformers==4.53.2 accelerate==1.8.1 safetensors \
       fastapi==0.115.12 "uvicorn[standard]==0.34.2"
WORKDIR /app
COPY app.py .
EXPOSE 8001
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8001"]
