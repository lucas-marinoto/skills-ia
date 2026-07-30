#!/usr/bin/env bash
set -euo pipefail

version="${1:?semantic-release version is required}"
: "${ECR_REGISTRY:?ECR_REGISTRY is required}"
: "${ECR_REPOSITORY:?ECR_REPOSITORY is required}"
: "${APP_DIRECTORY:?APP_DIRECTORY is required}"
: "${GITHUB_SHA:?GITHUB_SHA is required}"
: "${RELEASE_ENVIRONMENT:?RELEASE_ENVIRONMENT is required}"

short_sha="${GITHUB_SHA:0:7}"
image_tag="v${version}-${short_sha}"
image_uri="${ECR_REGISTRY}/${ECR_REPOSITORY}:${image_tag}"

write_metadata() {
  jq -n \
    --arg version "$version" \
    --arg image_tag "$image_tag" \
    --arg image_uri "$image_uri" \
    --arg git_sha "$GITHUB_SHA" \
    --arg environment "$RELEASE_ENVIRONMENT" \
    '{version:$version,image_tag:$image_tag,image_uri:$image_uri,git_sha:$git_sha,environment:$environment}' \
    > release-metadata.json
}

# semantic-release can be rerun after a failure that happened after the image push.
# Reuse the exact immutable artifact instead of rebuilding or mutating aliases.
if aws ecr describe-images \
  --repository-name "$ECR_REPOSITORY" \
  --image-ids "imageTag=$image_tag" \
  --query 'imageDetails[0].imageDigest' \
  --output text >/dev/null 2>&1; then
  echo "Immutable image already exists; reusing $image_uri"
  write_metadata
  exit 0
fi

docker build \
  --pull \
  --label "org.opencontainers.image.source=${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}" \
  --label "org.opencontainers.image.revision=${GITHUB_SHA}" \
  --label "org.opencontainers.image.version=${version}" \
  --label "com.example.environment=${RELEASE_ENVIRONMENT}" \
  --tag "$image_uri" \
  "$APP_DIRECTORY"

docker push "$image_uri"
write_metadata
