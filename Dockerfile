FROM python:3.14-slim

# The MCP registry reads the first label to check who owns the image.
LABEL io.modelcontextprotocol.server.name="io.github.abhiTronix/fast-mcp-gears" \
      org.opencontainers.image.source="https://github.com/abhiTronix/fast-mcp-gears" \
      org.opencontainers.image.licenses="Apache-2.0"

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /media /output \
    && chmod 1777 /output

WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY fast_mcp_gears ./fast_mcp_gears
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.15,source=/uv,target=/bin/uv \
    uv sync --frozen --no-dev --no-editable --no-cache --compile-bytecode

# /output is also a root, so that a tool can read what another one wrote. The server listens on 0.0.0.0
# because ports are published from there; it refuses to start HTTP without a token. FMM_MAX_JOBS is fixed
# because the CPU count ignores a container's limits. HOME is writable for any --user.
ENV PATH=/app/.venv/bin:$PATH \
    HOME=/tmp \
    FMM_ROOTS=/media:/output \
    FMM_OUTPUT_DIR=/output \
    FMM_BIND_HOST=0.0.0.0 \
    FMM_ALLOW_DEVICES=0 \
    FMM_MAX_JOBS=2

USER 1000:1000
WORKDIR /output
ENTRYPOINT ["fast-mcp-gears"]
