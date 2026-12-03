from __future__ import annotations

import os

from locust import HttpUser, between, events, task
from locust.exception import StopUser

P95_LIMIT_MS = 1000
MAX_FAILURE_RATIO = 0.01


class ReadOnlyGeoDataUser(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self) -> None:
        token = os.getenv("LOCUST_TOKEN")
        if token:
            self.client.headers["Authorization"] = f"Bearer {token}"
            return

        username = os.getenv("LOCUST_USERNAME")
        password = os.getenv("LOCUST_PASSWORD")
        if not username or not password:
            return
        with self.client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            name="/api/v1/auth/login",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure("Load-test account login failed")
                raise StopUser()
            access_token = response.json().get("access_token")
            if not access_token:
                response.failure("Login response did not contain an access token")
                raise StopUser()
            self.client.headers["Authorization"] = f"Bearer {access_token}"

    @task(8)
    def liveness(self) -> None:
        self.client.get("/health/live", name="/health/live")

    @task(2)
    def paginated_catalog(self) -> None:
        self.client.get(
            "/api/v1/catalog/scenes?limit=50&offset=0",
            name="/api/v1/catalog/scenes",
        )


@events.quitting.add_listener
def enforce_load_thresholds(environment, **_kwargs) -> None:
    stats = environment.stats.total
    p95_ms = stats.get_response_time_percentile(0.95)
    if stats.num_requests and (
        stats.fail_ratio > MAX_FAILURE_RATIO or p95_ms > P95_LIMIT_MS
    ):
        environment.process_exit_code = 1
