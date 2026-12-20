#!/usr/bin/env bash
# Logs in and opens the task list twice a second, then reports how many requests
# failed. Each request uses the frontend, both services and the database.
# Run it in one terminal while you kill a pod or update the app in another.
# Usage: ./scripts/check-availability.sh 60
set -uo pipefail

seconds="${1:-60}"
url="${APP_URL:-http://localhost:30080}"
cookies="$(mktemp)"
trap 'unlink "$cookies"' EXIT

code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 -c "$cookies" \
  -d "username=check-$(date +%s)-$RANDOM&password=$(openssl rand -hex 12)" "$url/register")"
if [ "$code" != 302 ]; then
  echo "Could not register a test user at $url (HTTP $code). Is the app running?"
  exit 1
fi

echo "Checking $url/tasks for $seconds seconds..."
ok=0
failed=0
end=$((SECONDS + seconds))
while [ "$SECONDS" -lt "$end" ]; do
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 -b "$cookies" "$url/tasks")"
  if [ "$code" = 200 ]; then
    ok=$((ok + 1))
  else
    failed=$((failed + 1))
    echo "$(date +%T) FAILED (HTTP $code)"
  fi
  sleep 0.5
done
echo "Successful: $ok   Failed: $failed"
[ "$failed" -eq 0 ]
