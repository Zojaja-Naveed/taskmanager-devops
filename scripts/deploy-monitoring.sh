#!/usr/bin/env bash
# Deploys Prometheus, kube-state-metrics and Grafana to the "monitoring"
# namespace. Prometheus: port 30090. Grafana: port 30300, user admin.
set -euo pipefail
cd "$(dirname "$0")/.."

m() { kubectl -n monitoring "$@"; }

kubectl apply -f monitoring/00-namespace.yaml

# A random Grafana password, made once and kept in a Secret, never in a file.
if ! m get secret grafana-admin >/dev/null 2>&1; then
  m create secret generic grafana-admin --from-literal=password="$(openssl rand -hex 12)"
fi

# The Prometheus settings and the dashboard become ConfigMaps.
m create configmap prometheus-config --from-file=monitoring/prometheus.yml \
  --dry-run=client -o yaml | kubectl apply -f -
m create configmap grafana-dashboards --from-file=monitoring/dashboards/ \
  --dry-run=client -o yaml | kubectl apply -f -

# Restart Prometheus or Grafana only when their configuration changed.
hash="$(cat monitoring/prometheus.yml monitoring/dashboards/*.json monitoring/*.yaml | sha256sum | cut -c1-16)"
for file in monitoring/[1-9]*.yaml; do
  sed "s/CONFIG_HASH/$hash/" "$file" | kubectl apply -f -
done

for name in kube-state-metrics prometheus grafana; do
  m rollout status "deployment/$name" --timeout=300s
done
m get pods

echo
echo "Prometheus: http://<EC2 public IP>:30090"
echo "Grafana:    http://<EC2 public IP>:30300   user: admin"
echo "Grafana password: kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.password}' | base64 -d; echo"
