#!/usr/bin/env bash
# Removes everything the pipeline created: the app and monitoring on
# Kubernetes, the app's Docker containers and its local Docker images.
# The Minikube cluster itself keeps running.
# The database files stay in /data/taskmanager-postgres inside Minikube, so the
# next deployment finds its data again.
# Usage: ./scripts/cleanup.sh [TAG]
set -uo pipefail
cd "$(dirname "$0")/.."

tag="${1:-}"
user="${DOCKERHUB_USER:-zojaja}"
services="user-service task-service frontend"

echo "=== Kubernetes: app and monitoring"
# Deleting a namespace deletes its Deployments, Services, HPA, PVC, ConfigMaps
# and Secrets. Cluster-wide objects are deleted by name.
kubectl delete namespace taskmanager monitoring --ignore-not-found --wait=true --timeout=180s
kubectl delete pv postgres-pv --ignore-not-found
kubectl delete clusterrolebinding prometheus kube-state-metrics --ignore-not-found
kubectl delete clusterrole prometheus kube-state-metrics --ignore-not-found

echo "=== Docker: test containers"
docker compose -p taskmanager-test -f docker-compose.yml -f docker-compose.test.yml \
  down --volumes --remove-orphans 2>/dev/null || true

echo "=== Docker: app containers and images (only the ones this app builds)"
images=""
for svc in $services; do
  images="$images taskmanager-$svc:local $user/taskmanager-$svc:latest"
  [ -n "$tag" ] && images="$images $user/taskmanager-$svc:$tag"
done
images="$images taskmanager-functional-tests:local"

for image in $images; do
  containers="$(docker ps -aq --filter "ancestor=$image" 2>/dev/null)"
  [ -n "$containers" ] && docker rm -f $containers
  docker image rm "$image" >/dev/null 2>&1 && echo "Removed $image"
done

echo "=== Left over (should be empty)"
kubectl get namespace taskmanager monitoring --ignore-not-found
docker images --format '{{.Repository}}:{{.Tag}}' | grep taskmanager || echo "No app images left"
exit 0
