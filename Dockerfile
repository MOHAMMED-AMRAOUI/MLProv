FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG MONETDB_VERSION=11.55.7
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates curl gnupg python3 python3-venv openjdk-11-jre-headless \
    && curl -fsSL https://dev.monetdb.org/downloads/MonetDB-GPG-KEY.gpg \
      -o /usr/share/keyrings/monetdb.gpg \
    && gpg --show-keys --with-colons /usr/share/keyrings/monetdb.gpg \
      | grep -q DBCE562594D719597B54CE853F1AD47F5521A603 \
    && printf 'deb [signed-by=/usr/share/keyrings/monetdb.gpg] https://dev.monetdb.org/downloads/deb/ jammy monetdb\n' \
      > /etc/apt/sources.list.d/monetdb.list \
    && printf 'Package: monetdb-* monetdb5-* libmonetdb*\nPin: version %s\nPin-Priority: 1001\n' "$MONETDB_VERSION" \
      > /etc/apt/preferences.d/monetdb \
    && apt-get update && apt-get install -y --no-install-recommends \
      monetdb-sql="$MONETDB_VERSION" monetdb-client="$MONETDB_VERSION" \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    MPLBACKEND=Agg MPLCONFIGDIR=/tmp/matplotlib
WORKDIR /opt/mlprov
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

RUN groupadd --gid 1000 mlprov && useradd --uid 1000 --gid 1000 --create-home mlprov \
    && mkdir -p /var/lib/mlprov/monetdb \
    && chown -R mlprov:mlprov /var/lib/mlprov
COPY --chown=mlprov:mlprov MLProvRecorder ./MLProvRecorder
COPY --chown=mlprov:mlprov dfa-lib-python ./dfa-lib-python
COPY --chown=mlprov:mlprov data ./data
COPY --chown=mlprov:mlprov DfAnalyzer ./DfAnalyzer
COPY --chown=mlprov:mlprov NOTICE.txt ./
COPY --chown=mlprov:mlprov Evaluation_simple ./Evaluation_simple
COPY --chown=mlprov:mlprov docker ./docker
USER mlprov
ENTRYPOINT ["python", "/opt/mlprov/docker/entrypoint.py"]
CMD ["evaluation"]
