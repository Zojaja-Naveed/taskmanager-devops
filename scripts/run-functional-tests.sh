#!/usr/bin/env bash
# Starts a temporary copy of the app, runs the Selenium tests against it, then
# removes it. Your normal app and its data are not touched.
# Results: reports/functional (report.html, results.xml, screenshots)
set -uo pipefail
cd "$(dirname "$0")/.."

rm -rf reports/functional
mkdir -p reports/functional
TEST_USER="$(id -u):$(id -g)"
export TEST_USER

compose() {
  docker compose -p taskmanager-test \
    -f docker-compose.yml -f docker-compose.test.yml "$@"
}
trap 'compose down --volumes >/dev/null 2>&1' EXIT

compose build || exit 1
compose run --rm functional-tests
result=$?

if [ "$result" -ne 0 ]; then
  echo "=== Service logs, to help find the problem"
  compose logs --tail 30 user-service task-service frontend
fi
exit "$result"
