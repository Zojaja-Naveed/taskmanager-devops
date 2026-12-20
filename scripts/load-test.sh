#!/usr/bin/env bash
# Increases the load in steps and records how the autoscaler reacts.
# Takes about 9 minutes. Results: reports/scaling.csv
set -uo pipefail
cd "$(dirname "$0")/.."

k() { kubectl -n taskmanager "$@"; }
mkdir -p reports
results=reports/scaling.csv
echo "time,replicas,cpu_percent_of_request" > "$results"

record() {
  local line
  line="$(date +%T),$(k get hpa task-service \
    -o jsonpath='{.status.currentReplicas},{.status.currentMetrics[0].resource.current.averageUtilization}')"
  echo "$line" >> "$results"
  echo "$line" | awk -F, '{printf "%s  replicas=%s  cpu=%s\n", $1, $2, ($3 == "" ? "no reading yet" : $3 "%")}'
}

# The task-service image already has Python and requests, so reuse it.
image="$(k get deployment task-service -o jsonpath='{.spec.template.spec.containers[0].image}')"
k delete pod load-generator --ignore-not-found >/dev/null
k create configmap load-generator --from-file=scripts/load_generator.py \
  --dry-run=client -o yaml | k apply -f - >/dev/null
k apply -f - >/dev/null <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: load-generator
spec:
  restartPolicy: Never
  automountServiceAccountToken: false
  containers:
    - name: load-generator
      image: $image
      command: [python, /load/load_generator.py]
      resources:
        requests: {cpu: 50m, memory: 64Mi}
        limits: {cpu: 500m, memory: 160Mi}
      volumeMounts:
        - {name: script, mountPath: /load}
  volumes:
    - name: script
      configMap:
        name: load-generator
YAML

phase=Pending
while [ "$phase" = Pending ] || [ "$phase" = Running ]; do
  record
  sleep 15
  phase="$(k get pod load-generator -o jsonpath='{.status.phase}')"
done
echo "=== Load finished ($phase)"
k logs load-generator

echo "=== Waiting for the autoscaler to remove the extra pods"
for _ in $(seq 10); do
  record
  sleep 15
done

k delete pod/load-generator configmap/load-generator >/dev/null
echo "=== Saved to $results"
[ "$phase" = Succeeded ]
