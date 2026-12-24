FROM python:3.11-slim

WORKDIR /app

# libgomp1 is required by LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/pyproject.toml /app/backend/pyproject.toml
RUN pip install --no-cache-dir uv && \
    uv pip install --system --no-cache \
      "fastapi>=0.115,<1.0" \
      "uvicorn[standard]>=0.32,<1.0" \
      "pydantic>=2.9,<3.0" \
      "pydantic-settings>=2.6,<3.0" \
      "sqlalchemy>=2.0,<3.0" \
      "psycopg[binary]>=3.2,<4.0" \
      "redis>=5.2,<6.0" \
      "httpx>=0.27,<1.0" \
      "numpy>=1.26,<3.0" \
      "pandas>=2.2,<3.0" \
      "scikit-learn>=1.5,<2.0" \
      "lightgbm>=4.5,<5.0" \
      "shap>=0.46,<1.0" \
      "joblib>=1.4,<2.0" \
      "ortools>=9.11,<10.0" \
      "h3>=4.1,<5.0"

COPY sim /app/sim
COPY ml /app/ml
COPY backend /app/backend

ENV PYTHONPATH=/app:/app/backend

# Pre-train model artifact on build so container starts fast and deterministically
RUN python -m ml.train

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
