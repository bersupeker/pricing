#!/usr/bin/env bash
# Upload site/ to the public S3 static-website bucket.
# Config comes from env vars or scripts/deploy.env (gitignored), e.g.:
#   AWS_PROFILE=pricing-dashboard
#   BUCKET=pricing-dashboard-102364304304
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f scripts/deploy.env ] && source scripts/deploy.env
: "${BUCKET:?Set BUCKET (in scripts/deploy.env or the environment)}"
export AWS_PROFILE="${AWS_PROFILE:-pricing-dashboard}"

aws s3 sync site/ "s3://${BUCKET}" --delete --exclude ".DS_Store"
echo "Deployed: http://${BUCKET}.s3-website.eu-north-1.amazonaws.com"
