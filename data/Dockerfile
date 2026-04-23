# syntax=docker/dockerfile:1.7
# Data-build job: runs build_oil_data.py via uv and rewrites
# frontend/public/data/crude_oil.json. Intended to be invoked through
# docker-compose with the host frontend/public/data directory mounted in,
# so regeneration touches the source tree directly.

FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# Cache layer: lockfile-less resolution over just pyproject.toml.
COPY pyproject.toml ./
RUN uv sync --no-install-project

# Copy the build script.
COPY data/build_oil_data.py ./data/build_oil_data.py

CMD ["uv", "run", "python", "data/build_oil_data.py"]
