#!/usr/bin/env bash
# Runs each service's unit tests in a clean Python container.
# Results: reports/unit/<service>.xml
set -uo pipefail
cd "$(dirname "$0")/.."

rm -rf reports/unit
mkdir -p reports/unit
failed=0

for service in user-service task-service frontend; do
  echo "=== Unit tests: $service"
  docker run --rm \
    --user "$(id -u):$(id -g)" \
    -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1 \
    -v "$PWD/services/$service:/app" \
    -v "$PWD/reports/unit:/reports" \
    -w /app \
    python:3.12-slim \
    sh -c "pip install --quiet --no-warn-script-location --disable-pip-version-check -r requirements-test.txt \
      && python -m pytest -v -p no:cacheprovider --junitxml=/reports/$service.xml" \
    || failed=1
done

exit "$failed"
