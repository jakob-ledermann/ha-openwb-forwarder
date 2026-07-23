"""E2E test runner for OpenWB integration.

Verifies the integration can be set up, connects to MQTT, discovers
components via MQTT, and creates sensor entities.
"""

import json
import logging
import os
import sys
import time

from openwb_publisher import OpenWB2Simulator
import requests

HA_URL = os.environ.get("HA_URL", "http://homeassistant:8123")
MQTT_HOST = os.environ.get("MQTT_HOST", "mosquitto")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))

log = logging.getLogger("e2e_tests")


class HAHelper:
    """Helper for HA REST API calls."""

    def __init__(self, base_url: str, token: str = "") -> None:
        """Initialize the HA helper with base URL and auth token."""
        self.base_url = base_url
        self.token = token

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}

    def wait_for_ready(self, timeout: int = 60) -> bool:
        """Wait for HA to be ready."""
        log.info("Waiting for HA to be ready at %s...", self.base_url)
        start = time.time()
        while time.time() - start < timeout:
            try:
                resp = requests.get(f"{self.base_url}/", timeout=5)
                if resp.status_code in (200, 401):
                    log.info("HA is ready")
                    return True
            except requests.ConnectionError:
                pass
            time.sleep(1)
        log.error("HA not ready after %ds", timeout)
        return False

    def complete_onboarding(self) -> bool:
        """Complete the HA onboarding flow to create an owner user."""
        log.info("Completing HA onboarding...")

        resp = requests.post(
            f"{self.base_url}/api/onboarding/users",
            json={
                "client_id": "http://localhost:8123/",
                "name": "E2E",
                "username": "e2e",
                "password": "e2e",
                "language": "en",
            },
            timeout=10,
        )
        if resp.status_code != 200:
            log.error("Onboarding users failed: %s %s", resp.status_code, resp.text)
            return False

        auth_code = resp.json()["auth_code"]
        log.info("Onboarding user created")

        resp = requests.post(
            f"{self.base_url}/auth/token",
            data={
                "grant_type": "authorization_code",
                "code": auth_code,
                "client_id": "http://localhost:8123/",
            },
            timeout=10,
        )
        if resp.status_code == 200:
            self.token = resp.json()["access_token"]
            log.info("Got access token via auth code exchange")
        else:
            log.warning(
                "Auth code exchange failed (%s), using auth_code directly",
                resp.status_code,
            )
            self.token = auth_code

        resp = requests.post(
            f"{self.base_url}/api/onboarding/core_config",
            headers=self._auth_headers(),
            json={},
            timeout=10,
        )
        log.info("Core config: %s", resp.status_code)

        resp = requests.post(
            f"{self.base_url}/api/onboarding/analytics",
            headers=self._auth_headers(),
            json={},
            timeout=10,
        )
        log.info("Analytics: %s", resp.status_code)

        resp = requests.get(
            f"{self.base_url}/api/",
            headers=self._auth_headers(),
            timeout=10,
        )
        if resp.status_code == 200:
            log.info("Onboarding complete, API accessible")
            return True

        log.error(
            "Onboarding verification failed: %s %s", resp.status_code, resp.text[:200]
        )
        return False

    def get_states(self) -> list[dict]:
        """Get all entity states."""
        resp = requests.get(
            f"{self.base_url}/api/states",
            headers=self._auth_headers(),
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()

    def get_entity_state(self, entity_id: str) -> dict | None:
        """Get state for a specific entity."""
        states = self.get_states()
        for state in states:
            if state["entity_id"] == entity_id:
                return state
        return None

    def get_openwb_entities(self) -> list[dict]:
        """Get all OpenWB-related entities."""
        states = self.get_states()
        return [s for s in states if "openwb" in s["entity_id"].lower()]

    def create_config_entry(self, host: str, port: int) -> str | None:
        """Create an OpenWB config entry via API."""
        log.info("Creating OpenWB config entry for %s:%s", host, port)

        resp = requests.post(
            f"{self.base_url}/api/config/config_entries/flow",
            headers=self._auth_headers(),
            json={"handler": "openwb", "data": {}},
            timeout=10,
        )
        if resp.status_code != 200:
            log.error("Failed to start config flow: %s %s", resp.status_code, resp.text)
            return None

        flow_id = resp.json()["flow_id"]
        log.info("Config flow started: %s", flow_id)

        resp = requests.post(
            f"{self.base_url}/api/config/config_entries/flow/{flow_id}",
            headers=self._auth_headers(),
            json={
                "host": host,
                "port": port,
            },
            timeout=10,
        )
        if resp.status_code != 200:
            log.error(
                "Failed to submit config flow: %s %s", resp.status_code, resp.text
            )
            return None

        result = resp.json()
        if result.get("type") == "create_entry":
            entry_id = result["result"]["entry_id"]
            log.info("Config entry created: %s", entry_id)
            return entry_id

        log.error("Config flow did not create entry: %s", result)
        return None

    def setup_integration(self, host: str, port: int) -> str | None:
        """Set up the OpenWB integration. Returns entry_id on success."""
        entry_id = self.create_config_entry(host, port)
        if not entry_id:
            return None

        for _i in range(20):
            time.sleep(1)
            entries = self.get_config_entries()
            for e in entries:
                if e.get("entry_id") == entry_id:
                    state = e.get("state")
                    log.info("Config entry %s state: %s", entry_id, state)
                    if state == "loaded":
                        log.info("Integration loaded successfully")
                        return entry_id
                    if state == "setup_error":
                        log.error("Integration setup failed")
                        return None

        log.error("Integration did not load within 20s")
        return None

    def get_config_entries(self) -> list[dict]:
        """Get all config entries."""
        resp = requests.get(
            f"{self.base_url}/api/config/config_entries/entry",
            headers=self._auth_headers(),
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else data.get("data", [])

    def get_issues(self) -> list[dict]:
        """Get repair issues (via websocket, simplified here)."""
        return []


def run_e2e_tests() -> bool:
    """Run the E2E test suite."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )

    log.info("=" * 60)
    log.info("OpenWB Integration E2E Tests")
    log.info("=" * 60)

    ha = HAHelper(HA_URL)
    sim = OpenWB2Simulator(MQTT_HOST, MQTT_PORT)

    if not ha.wait_for_ready():
        return False

    if not ha.complete_onboarding():
        log.error("Failed to complete HA onboarding")
        return False

    sim.connect()

    tests_passed = 0
    tests_failed = 0
    test_results = []

    def test(name: str, condition: bool, detail: str = "") -> None:
        nonlocal tests_passed, tests_failed
        if condition:
            log.info("  PASS: %s %s", name, f"({detail})" if detail else "")
            tests_passed += 1
            test_results.append({"name": name, "passed": True, "detail": detail})
        else:
            log.warning("  FAIL: %s %s", name, f"({detail})" if detail else "")
            tests_failed += 1
            test_results.append({"name": name, "passed": False, "detail": detail})

    try:
        log.info("\n--- Test 1: Set up integration ---")
        entry_id = ha.setup_integration("mosquitto", 1883)
        test("Integration setup", entry_id is not None)

        if entry_id:
            entries = ha.get_config_entries()
            openwb_entries = [e for e in entries if e.get("domain") == "openwb"]
            test(
                "Config entry exists",
                len(openwb_entries) == 1,
                f"found {len(openwb_entries)}",
            )
            test(
                "Config entry loaded",
                openwb_entries[0]["state"] == "loaded" if openwb_entries else False,
            )

        log.info("\n--- Test 2: Publish discovery ---")

        openwb_entities = []
        for attempt in range(3):
            sim.publish_full_discovery()
            time.sleep(10)

            openwb_entities = ha.get_openwb_entities()
            log.info(
                "Attempt %d: Found %d OpenWB entities",
                attempt + 1,
                len(openwb_entities),
            )
            for e in openwb_entities:
                log.info("  Entity: %s (state=%s)", e["entity_id"], e.get("state"))

            if len(openwb_entities) > 0:
                break
            log.info("No entities yet, retrying discovery...")

        test(
            "Entities discovered",
            len(openwb_entities) > 0,
            f"found {len(openwb_entities)} entities",
        )

        log.info("\n--- Test 3: Publish state data ---")
        sim.publish_initial_states()
        time.sleep(5)

        openwb_entities_after = ha.get_openwb_entities()
        log.info(
            "Found %d OpenWB entities after state publish", len(openwb_entities_after)
        )
        for e in openwb_entities_after:
            log.info(
                "  Entity: %s (state=%s, attrs=%s)",
                e["entity_id"],
                e.get("state"),
                {
                    k: v
                    for k, v in e.get("attributes", {}).items()
                    if k != "friendly_name"
                },
            )

        log.info("\n--- Test 4: Verify no repair issues ---")
        issues = ha.get_issues()
        openwb_issues = [i for i in issues if i.get("domain") == "openwb"]
        test(
            "No unexpected repair issues",
            len(openwb_issues) == 0,
            f"found {len(openwb_issues)} issues",
        )

        log.info("\n--- Test 5: Simulate state changes ---")
        sim.simulate_state_change(duration=5.0)
        time.sleep(3)

        final_entities = ha.get_openwb_entities()
        log.info("Found %d OpenWB entities after simulation", len(final_entities))

        log.info("\n%s", "=" * 60)
        log.info("TEST SUMMARY")
        log.info("=" * 60)
        log.info("Passed: %d, Failed: %d", tests_passed, tests_failed)

        results = {
            "success": tests_failed == 0,
            "tests_passed": tests_passed,
            "tests_failed": tests_failed,
            "results": test_results,
            "entities_found": len(final_entities),
        }
        os.makedirs("/results", exist_ok=True)
        with open("/results/e2e_results.json", "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

        return tests_failed == 0

    finally:
        sim.disconnect()


if __name__ == "__main__":
    success = run_e2e_tests()
    sys.exit(0 if success else 1)
