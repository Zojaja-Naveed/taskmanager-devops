#!/usr/bin/env bash
# Deploys one version of the app to Kubernetes and waits until it is running.
# Usage: ./scripts/deploy.sh 1.0
set -euo pipefail
cd "$(dirname "$0")/.."

tag="${1:-1.0}"
user="${DOCKERHUB_USER:-zojaja}"

kubectl apply -f k8s/00-namespace.yaml

# Turn .env into a Kubernetes Secret, so no password is stored in a YAML file.
kubectl -n taskmanager create secret generic app-secrets \
  --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -

# Apply the rest with the chosen version in place of 1.0.
for file in k8s/[1-9]*.yaml; do
  sed -e "s#zojaja/\(taskmanager-[a-z-]*\):1\.0#$user/\1:$tag#" \
    -e "s#value: \"1\.0\"#value: \"$tag\"#" "$file" | kubectl apply -f -
done

for name in postgres user-service task-service frontend; do
  kubectl -n taskmanager rollout status "deployment/$name" --timeout=300s
done
kubectl -n taskmanager get pods
