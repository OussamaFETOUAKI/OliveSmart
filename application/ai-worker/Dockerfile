FROM python:3.13-slim
WORKDIR /worker
COPY application/ai-worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY application/ai-worker/ .
COPY src/ /src/
ENV PYTHONPATH=/src
ENV MODEL_REGISTRY=/models BENCHMARK_RESULTS=/results TF_NUM_INTRAOP_THREADS=2 TF_NUM_INTEROP_THREADS=2
EXPOSE 8090
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8090"]
