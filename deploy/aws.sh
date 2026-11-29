#!/usr/bin/env bash
# Corre la AWS CLI SOLO con las credenciales de deploy/aws.env, ignorando ~/.aws (cuenta del trabajo).
# Uso: bash deploy/aws.sh lightsail get-regions
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
set -a; . "$DIR/aws.env"; set +a
unset AWS_SESSION_TOKEN AWS_PROFILE
export AWS_CONFIG_FILE="$DIR/.aws-none" AWS_SHARED_CREDENTIALS_FILE="$DIR/.aws-none"
AWS_BIN="${AWS_BIN:-/c/Program Files/Amazon/AWSCLIV2/aws}"
exec "$AWS_BIN" "$@"
