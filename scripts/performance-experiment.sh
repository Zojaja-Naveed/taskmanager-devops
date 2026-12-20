#!/usr/bin/env bash
# Compares the app under normal and high load, first with autoscaling held at
# 2 task-service pods, then with autoscaling up to 5 pods. Takes about 15
# minutes. Watch the Grafana dashboard while it runs.
# Usage: ./scripts/performance-experiment.sh [NORMAL_USERS] [HIGH_USERS]
set -uo pipefail
cd "$(dirname "$0")/.."

normal="${1:-20}"
high="${2:-120}"
k() { kubectl -n taskmanager "$@"; }
set_max_replicas() {
  k patch hpa task-service --type merge -p "{\"spec\":{\"maxReplicas\":$1}}" >/dev/null
}
replicas() { k get deployment task-service -o jsonpath='{.status.readyReplicas}'; }
wait_for_two_replicas() {
  echo "Waiting for task-service to return to 2 pods..."
  until [ "$(replicas)" = 2 ]; do sleep 10; done
}
run() { # USERS SECONDS NAME
  echo "=== $3: $1 users for $2 seconds ($(date +%T))"
  ./scripts/locust-test.sh "$1" "$2" "$3"
  echo "    task-service pods at the end: $(replicas)"
}

trap 'set_max_replicas 5' EXIT # always give the autoscaler its limit back
mkdir -p reports/locust
echo "--- Experiment $(date '+%F %T')" >> reports/locust/summary.txt

echo "### Part 1: autoscaling held at 2 pods"
set_max_replicas 2
wait_for_two_replicas
run "$normal" 120 normal-load
run "$high" 180 high-load-2-pods

echo "### Part 2: autoscaling allowed up to 5 pods"
set_max_replicas 5
sleep 60 # let the app settle between the two parts
run "$high" 240 high-load-autoscaled

echo
echo "### Summary (also in reports/locust/summary.txt)"
tail -n 3 reports/locust/summary.txt
