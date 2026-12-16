# ci-fix-agent runtime image.
# The agent executes the target repository's tests, so run it as an unprivileged
# user and give the container only the access it needs. For offline runs
# (scripted model, eval) use --network none.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 agent

WORKDIR /opt/ci-fix-agent
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY benchmark ./benchmark
RUN pip install --no-cache-dir .

ENV CI_FIX_CASES_DIR=/opt/ci-fix-agent/benchmark/cases \
    PYTHONDONTWRITEBYTECODE=1

USER agent
WORKDIR /work
ENTRYPOINT ["ci-fix-agent"]
CMD ["eval"]
