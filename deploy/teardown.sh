#!/usr/bin/env bash
# Delete Find-a-Time: the API stack, and the website bucket with its stack.
# Deleting the API stack also deletes the Events table and all its data.

set -euo pipefail

REGION=us-east-1
STATIC_STACK=find-a-time-static
API_STACK=find-a-time-api
export AWS_PAGER=""

echo "deleting $API_STACK"
aws cloudformation delete-stack --region "$REGION" --stack-name "$API_STACK"

if BUCKET="$(aws cloudformation describe-stacks --region "$REGION" \
    --stack-name "$STATIC_STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='BucketName'].OutputValue" \
    --output text 2>/dev/null)"; then
  echo "emptying $BUCKET"
  aws s3 rm "s3://$BUCKET" --recursive --region "$REGION"
fi

echo "deleting $STATIC_STACK"
aws cloudformation delete-stack --region "$REGION" --stack-name "$STATIC_STACK"

echo "waiting for both stacks to finish deleting"
aws cloudformation wait stack-delete-complete --region "$REGION" --stack-name "$STATIC_STACK"
aws cloudformation wait stack-delete-complete --region "$REGION" --stack-name "$API_STACK"
echo "done"