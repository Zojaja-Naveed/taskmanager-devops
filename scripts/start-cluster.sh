#!/usr/bin/env bash
# Creates the Minikube cluster, sized for a 4 GB machine.
# The ports are opened when the cluster is created and cannot be added later:
#   30080 the app, 30090 Prometheus, 30300 Grafana
set -euo pipefail

minikube start --driver=docker --cpus=2 --memory=2600mb \
  --ports=30080:30080,30090:30090,30300:30300
minikube addons enable metrics-server # gives the autoscaler its CPU readings
kubectl get nodes
