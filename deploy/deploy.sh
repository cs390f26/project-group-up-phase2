#!/usr/bin/env bash
# Deploy Find-a-Time: the S3 website stack, the API stack, then the pages.
# Usage: deploy/deploy.sh [branch]    (default branch: main)

set -euo pipefail

BRANCH="${1:-main}"
REGION=us-east-1
STATIC_STACK=find-a-time-static
API_STACK=find-a-time-api
export AWS_PAGER=""

cd "$(dirname "$0")/.."

stack_output() {
  aws cloudformation describe-stacks --region "$REGION" --stack-name "$1" \
    --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue" --output text
}

echo "deploying $STATIC_STACK"
aws cloudformation deploy --region "$REGION" \
  --stack-name "$STATIC_STACK" \
  --template-file deploy/static.yaml \
  --no-fail-on-empty-changeset

BUCKET="$(stack_output "$STATIC_STACK" BucketName)"
WEBSITE_URL="$(stack_output "$STATIC_STACK" WebsiteURL)"

VPC_ID="$(aws ec2 describe-vpcs --region "$REGION" \
  --filters Name=is-default,Values=true \
  --query 'Vpcs[0].VpcId' --output text)"
SUBNET_A="$(aws ec2 describe-subnets --region "$REGION" \
  --filters Name=default-for-az,Values=true Name=availability-zone,Values=us-east-1a \
  --query 'Subnets[0].SubnetId' --output text)"
SUBNET_B="$(aws ec2 describe-subnets --region "$REGION" \
  --filters Name=default-for-az,Values=true Name=availability-zone,Values=us-east-1b \
  --query 'Subnets[0].SubnetId' --output text)"

echo "deploying $API_STACK from branch $BRANCH"
aws cloudformation deploy --region "$REGION" \
  --stack-name "$API_STACK" \
  --template-file deploy/cloudformation.yaml \
  --no-fail-on-empty-changeset \
  --parameter-overrides \
    VpcId="$VPC_ID" SubnetIdA="$SUBNET_A" SubnetIdB="$SUBNET_B" \
    GitBranch="$BRANCH" WebsiteOrigin="$WEBSITE_URL"

API_URL="http://$(stack_output "$API_STACK" LoadBalancerDNSName)"

echo "uploading pages to $BUCKET"
aws s3 sync ui/ "s3://$BUCKET" --region "$REGION" --exclude config.js --delete
echo "const DEPLOY_URL = \"$API_URL\";" | aws s3 cp - "s3://$BUCKET/config.js" \
  --region "$REGION" --content-type application/javascript

echo
echo "Website: $WEBSITE_URL"
echo "API:     $API_URL"
echo "New instances take a few minutes to install before the site can load events."