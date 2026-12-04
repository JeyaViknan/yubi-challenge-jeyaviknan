# Production image for the Argus auditor (command: voxassure).
# Base image pinned by multi-arch index digest (python 3.12.16, Debian trixie slim),
# so the same reference resolves on linux/amd64 and linux/arm64.
FROM python:3.12.16-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONHASHSEED=0 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Dependencies first so this layer is cached across source edits.
# --require-hashes: every wheel must match the lockfile hash.
# --only-binary: never compile from source (no toolchain, no surprises).
COPY requirements.lock ./
RUN pip install --require-hashes --only-binary=:all: --no-deps -r requirements.lock

COPY src/ src/
COPY policies/ policies/
COPY data/sample/ data/sample/

RUN printf '#!/bin/sh\nexec python -m voxassure "$@"\n' > /usr/local/bin/voxassure \
    && chmod 0755 /usr/local/bin/voxassure \
    && useradd --no-log-init --create-home --uid 10001 auditor

USER 10001
ENTRYPOINT ["voxassure"]
CMD ["run", "--input", "data/sample", "--out", "out"]
