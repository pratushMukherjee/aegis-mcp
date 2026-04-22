FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Install dependencies first to leverage Docker layer caching.
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the project.
COPY src /app/src
COPY seed /app/seed
COPY scripts /app/scripts
COPY pyproject.toml /app/pyproject.toml
COPY README.md /app/README.md

EXPOSE 8000

CMD ["uvicorn", "aegis.gateway.app:app", "--host", "0.0.0.0", "--port", "8000"]
