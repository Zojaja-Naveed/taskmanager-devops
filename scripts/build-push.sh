#!/usr/bin/env bash
# Builds the three images and uploads them to DockerHub.
# Usage: ./scripts/build-push.sh 2.0
set -euo pipefail
cd "$(dirname "$0")/.."

tag="${1:?Give a version, for example: $0 2.0}"
user="${DOCKERHUB_USER:-zojaja}"

for service in user-service task-service frontend; do
  image="$user/taskmanager-$service:$tag"
  docker build -t "$image" "services/$service"
  docker push "$image"
done
