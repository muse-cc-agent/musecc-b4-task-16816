FROM python:3.12.7-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/workspace/app
WORKDIR /workspace
COPY requirements.lock /workspace/requirements.lock
RUN pip install --no-cache-dir -r requirements.lock
COPY app /workspace/app
COPY db/init /workspace/db/init
COPY fixtures /workspace/fixtures
COPY instruction.md /workspace/instruction.md
CMD ["python3", "-B", "-m", "riskmig", "bench", "--records", "20000", "--seed", "16816"]
