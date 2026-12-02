#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then
    echo '.env existe : conservé sans modification.'
    exit 0
fi
umask 077
password=$(od -An -N24 -tx1 /dev/urandom | tr -d ' \n')
{
    printf 'COMPOSE_PROJECT_NAME=mlprov_%s\n' "$(id -u)"
    printf 'LOCAL_UID=%s\nLOCAL_GID=%s\n' "$(id -u)" "$(id -g)"
    printf 'MLPROV_DB_PASSWORD=%s\n' "$password"
} > .env
echo '.env créé : identité locale et mot de passe aléatoire, non affiché.'
