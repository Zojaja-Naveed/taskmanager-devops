#!/usr/bin/env bash
# Runs Locust against the app with a set number of users, then prints a summary.
# Usage: ./scripts/locust-test.sh USERS SECONDS NAME
# Example: ./scripts/locust-test.sh 20 120 normal
# Results: reports/locust/NAME.html and NAME_stats.csv
set -euo pipefail
cd "$(dirname "$0")/.."

users="${1:?Give the number of users, the seconds and a name, e.g. 20 120 normal}"
seconds="${2:?Give the number of seconds}"
name="${3:?Give a name for the results}"
url="${APP_URL:-http://localhost:30080}"
spawn_rate=$(( users / 10 > 1 ? users / 10 : 1 )) # users added per second

mkdir -p reports/locust
docker run --rm --network "${DOCKER_NETWORK:-host}" \
  --user "$(id -u):$(id -g)" \
  -v "$PWD/tests/load:/mnt/locust:ro" \
  -v "$PWD/reports/locust:/reports" \
  locustio/locust:2.48.0 \
  -f /mnt/locust/locustfile.py --headless --only-summary \
  --users "$users" --spawn-rate "$spawn_rate" --run-time "${seconds}s" \
  --host "$url" --csv "/reports/$name" --html "/reports/$name.html" >/dev/null 2>&1 || true

stats="reports/locust/${name}_stats.csv"
if [ ! -f "$stats" ]; then
  echo "Locust did not produce results. Is the app running at $url?"
  exit 1
fi

# Print the "Aggregated" line of the results, looked up by column name.
awk -F, -v name="$name" -v users="$users" '
  NR == 1 { for (i = 1; i <= NF; i++) col[$i] = i; next }
  $col["Name"] == "Aggregated" {
    printf "%-20s users=%-4s requests/s=%-7.1f average=%.0fms p95=%sms failures=%s of %s\n",
      name, users, $col["Requests/s"], $col["Average Response Time"],
      $col["95%"], $col["Failure Count"], $col["Request Count"]
  }' "$stats" | tee -a reports/locust/summary.txt
