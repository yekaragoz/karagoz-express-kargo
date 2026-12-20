FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PORT=8000 \
    MPLBACKEND=Agg \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1

RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*

COPY requirements-web.txt .
RUN pip install --no-cache-dir -r requirements-web.txt

COPY . .
RUN python -c "from polish_core import generate_karagoz_icon; from assets_manager import ensure_default_assets; generate_karagoz_icon('.'); ensure_default_assets()" || true && python -m compileall -q .

EXPOSE 8000
CMD ["sh", "-c", "uvicorn web_app.server:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --timeout-keep-alive 30"]
