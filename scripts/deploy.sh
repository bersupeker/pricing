#!/usr/bin/env bash
# Upload site/ to the private S3 bucket and invalidate the CloudFront cache.
# Config comes from env vars or scripts/deploy.env (gitignored), e.g.:
#   BUCKET=pricing-dashboard-xxxx
#   DISTRIBUTION_ID=E1234567890ABC
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f scripts/deploy.env ] && source scripts/deploy.env
: "${BUCKET:?Set BUCKET (in scripts/deploy.env or the environment)}"
: "${DISTRIBUTION_ID:?Set DISTRIBUTION_ID (in scripts/deploy.env or the environment)}"

aws s3 sync site/ "s3://${BUCKET}" --delete --exclude ".DS_Store"
aws cloudfront create-invalidation --distribution-id "${DISTRIBUTION_ID}" --paths "/*" \
  --query 'Invalidation.{Id:Id,Status:Status}' --output table
echo "Deployed. CloudFront may take a minute or two to serve the new version."
