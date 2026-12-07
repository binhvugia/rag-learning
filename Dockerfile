# Image cho project RAG: Python + đúng các thư viện trong requirements.txt (chromadb==1.5.9).
# docker-compose.yml dùng image này cho Chroma server, trang xem chunk và mọi script.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONIOENCODING=utf-8
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py config.yaml questions.json docs_sources.yaml ./
COPY prompts ./prompts
EXPOSE 8000 8501
CMD ["python", "chunk_viewer.py"]
