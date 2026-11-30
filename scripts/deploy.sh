#!/usr/bin/env bash
# Upload site/ to the S3 bucket and (once CloudFront exists) invalidate its cache.
# Config comes from env vars or scripts/deploy.env (gitignored), e.g.:
#   AWS_PROFILE=pricing-dashboard
#   BUCKET=pricing-dashboard-102364304304
#   DISTRIBUTION_ID=E1234567890ABC   # leave empty until CloudFront is set up
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f scripts/deploy.env ] && source scripts/deploy.env
: "${BUCKET:?Set BUCKET (in scripts/deploy.env or the environment)}"
export AWS_PROFILE="${AWS_PROFILE:-pricing-dashboard}"

aws s3 sync site/ "s3://${BUCKET}" --delete --exclude ".DS_Store"

if [ -n "${DISTRIBUTION_ID:-}" ]; then
  aws cloudfront create-invalidation --distribution-id "${DISTRIBUTION_ID}" --paths "/*" \
    --query 'Invalidation.{Id:Id,Status:Status}' --output table
  echo "Deployed. CloudFront may take a minute or two to serve the new version."
else
  echo "Deployed to S3. No DISTRIBUTION_ID set, so no CloudFront invalidation."
fi
