FROM python:3.12.7-slim-bookworm AS base
WORKDIR /workspace
COPY app /workspace/app
ENV PYTHONPATH=/workspace/app PYTHONDONTWRITEBYTECODE=1
CMD ["python3", "-m", "riskmig", "bench", "--records", "20000", "--seed", "16816"]

FROM base AS verify
RUN pip install --no-cache-dir "pytest==8.3.4"
COPY tests /tests
COPY solution /solution
COPY audit /audit
COPY milestones /milestones
COPY checkpoints /checkpoints
COPY instruction.md task.yaml README.md LICENSE LICENSE_AND_PROVENANCE.md /workspace/
WORKDIR /workspace
CMD ["python3", "-m", "pytest", "/tests", "-q"]
