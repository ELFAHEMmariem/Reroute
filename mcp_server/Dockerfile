FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
ENV KB_DIR=/app/data/kb DATA_DIR=/app/data CHROMA_PATH=/state/chroma AUDIT_LOG=/state/audit.jsonl
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/health')"
CMD ["python", "server.py"]
