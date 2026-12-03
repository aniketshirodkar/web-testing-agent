# macOS with Docker Desktop: host networking does not reach localhost the
# same way, so the agent uses host.docker.internal.
# docker build -t web-testing-agent .
# docker run --rm -e XAI_API_KEY -v "$PWD/runs:/app/runs" -v "$PWD/memory:/app/memory" web-testing-agent python -m agent.run --url http://host.docker.internal:8080 --mode warm --live
#
# The image build does not need XAI_API_KEY. Pass the key at run time with -e.

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m playwright install --with-deps chromium

COPY . .

# Key is read when the process starts, not when the image is built.
CMD ["python", "-m", "agent.run", "--url", "http://host.docker.internal:8080", "--mode", "warm", "--live"]
