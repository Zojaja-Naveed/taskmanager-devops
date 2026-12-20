"""Locust load test: each simulated user registers, then mostly views their
task list and sometimes adds a task, like a real visitor."""

import uuid

from locust import HttpUser, between, task


class TaskManagerUser(HttpUser):
    wait_time = between(1, 2)  # seconds a user "thinks" between actions

    def on_start(self):
        account = {"username": f"locust-{uuid.uuid4().hex[:12]}", "password": uuid.uuid4().hex}
        with self.client.post(
            "/register", data=account, allow_redirects=False,
            name="register", catch_response=True,
        ) as response:
            if response.status_code != 302:
                response.failure(f"registration failed: HTTP {response.status_code}")

    @task(5)
    def view_tasks(self):
        with self.client.get("/tasks", name="view tasks", catch_response=True) as response:
            if "Tasks" not in response.text:
                response.failure("task list not shown")

    @task(1)
    def add_task(self):
        self.client.post(
            "/tasks", data={"title": "Locust task"}, allow_redirects=False, name="add task"
        )
