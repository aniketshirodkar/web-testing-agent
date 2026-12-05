# macOS with Docker Desktop: host networking does not reach localhost the
# same way, so the agent uses host.docker.internal.
# docker build -t web-testing-agent .
# docker run --rm -e XAI_API_KEY --shm-size=1g \
#   -v "$PWD/runs:/app/runs" -v "$PWD/memory:/app/memory" \
#   web-testing-agent python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
#
# The image build does not need XAI_API_KEY. Pass the key at run time with -e.
# seeds/ is excluded by .dockerignore and is not in the image.
# docker_warm_1 already completed this path.

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
# libatomic1 is required to run Playwright's driver on slim, before --with-deps.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

COPY . .

# Key is read when the process starts, not when the image is built.
CMD ["python", "-m", "agent.run", "--url", "http://host.docker.internal:8080", "--mode", "warm", "--live"]
