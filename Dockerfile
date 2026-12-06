# Reproducible build/test environment for the MBSE MAS Grid Defender
# research prototype. SIMULATION ONLY - no physical equipment access.
FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential curl ca-certificates git \
    && rm -rf /var/lib/apt/lists/*

# Rust toolchain (pinned via rustup stable; Cargo.lock pins crate versions).
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
    | sh -s -- -y --profile minimal --default-toolchain stable
ENV PATH="/root/.cargo/bin:${PATH}"

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN cd grid_defender_core && cargo build --locked --bins

# Default: run the full check suite.
CMD ["bash", "-lc", "python scripts/check_reproduction_prerequisites.py && python -m pytest -q && cd grid_defender_core && cargo test --locked"]
