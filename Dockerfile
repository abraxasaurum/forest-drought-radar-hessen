# Reproduzierbare Umgebung für die Pipeline (Phase 1).
#   docker build -t drought-radar .
#   docker run --rm -u "$(id -u):$(id -g)" -v "$PWD/data:/app/data" -v "$PWD/outputs:/app/outputs" \
#              drought-radar python -m drought_radar.analysis
# openEO-/CDS-Zugang: Token-Dateien als Volume einhängen, nie ins Image kopieren:
#   -v ~/.local/share/openeo-python-client:/root/.local/share/openeo-python-client
#   -v ~/.cdsapirc:/root/.cdsapirc:ro
FROM mambaorg/micromamba:1.5-jammy
WORKDIR /app
COPY --chown=$MAMBA_USER:$MAMBA_USER environment.yml /tmp/environment.yml
RUN micromamba install -y -n base -f /tmp/environment.yml && micromamba clean -a -y
COPY --chown=$MAMBA_USER:$MAMBA_USER pyproject.toml ./
COPY --chown=$MAMBA_USER:$MAMBA_USER src ./src
COPY --chown=$MAMBA_USER:$MAMBA_USER config ./config
COPY --chown=$MAMBA_USER:$MAMBA_USER scripts ./scripts
ARG MAMBA_DOCKERFILE_ACTIVATE=1
RUN pip install --no-deps -e .
ENV DR_DATA_DIR=/app/data DR_OUTPUT_DIR=/app/outputs
CMD ["python", "-m", "drought_radar.analysis"]
