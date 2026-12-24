# Backend image for a Hugging Face Docker Space (also runs anywhere Docker does).
FROM python:3.11-slim

# Spaces run the container as user 1000; give it a home it can write to.
RUN useradd -m -u 1000 user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    HF_HOME=/home/user/.cache/huggingface \
    PYTHONUNBUFFERED=1
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
USER user
# CPU-only torch: the free hardware has no GPU, and this keeps the image far smaller.
RUN pip install --no-cache-dir --user torch==2.7.0 torchvision==0.22.0 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir --user -r requirements.txt

# Bake the embedding model into the image so a cold start doesn't download 2 GB.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')"

COPY --chown=user app ./app

# Uses /data when the Space has persistent storage, otherwise a folder in the
# container (wiped whenever the Space restarts).
ENV DATA_DIR=/home/user/data \
    LLM_PROVIDER=groq
EXPOSE 7860
CMD ["sh", "-c", "if [ -w /data ]; then export DATA_DIR=/data; fi; mkdir -p $DATA_DIR && exec uvicorn app.main:app --host 0.0.0.0 --port 7860"]
