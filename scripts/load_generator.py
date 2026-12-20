"""Sends more and more traffic to the task service. Runs inside the cluster;
start it with scripts/load-test.sh."""

import threading
import time
import uuid

import requests

USER_URL = "http://user-service:5001"
TASK_URL = "http://task-service:5002"
STAGES = [(2, 60), (5, 90), (10, 90), (30, 120)]  # (simulated users, seconds)
PAUSE_SECONDS = 0.2


def get_auth_header():
    account = {"username": f"load-{uuid.uuid4().hex[:10]}", "password": uuid.uuid4().hex}
    requests.post(f"{USER_URL}/register", json=account, timeout=30).raise_for_status()
    login = requests.post(f"{USER_URL}/login", json=account, timeout=30)
    login.raise_for_status()
    return {"Authorization": f"Bearer {login.json()['token']}"}


def simulate_user(headers, stop_at, times, errors):
    while time.monotonic() < stop_at:
        start = time.monotonic()
        try:
            response = requests.get(f"{TASK_URL}/tasks", headers=headers, timeout=10)
            response.raise_for_status()
            times.append(time.monotonic() - start)
        except requests.RequestException as error:
            errors.append(str(error))
        time.sleep(PAUSE_SECONDS)


def run_stage(headers, users, seconds):
    times, errors = [], []
    stop_at = time.monotonic() + seconds
    threads = [
        threading.Thread(target=simulate_user, args=(headers, stop_at, times, errors))
        for _ in range(users)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    times.sort()
    average = sum(times) / len(times) * 1000 if times else 0
    p95 = times[int(len(times) * 0.95)] * 1000 if times else 0
    print(
        f"RESULT users={users} requests/s={len(times) / seconds:.1f} "
        f"average={average:.0f}ms p95={p95:.0f}ms errors={len(errors)}",
        flush=True,
    )


def main():
    headers = get_auth_header()
    for number in range(20):
        requests.post(
            f"{TASK_URL}/tasks",
            json={"title": f"Load test task {number}"},
            headers=headers,
            timeout=30,
        ).raise_for_status()
    for users, seconds in STAGES:
        print(f"STAGE {users} users for {seconds} seconds", flush=True)
        run_stage(headers, users, seconds)


if __name__ == "__main__":
    main()
