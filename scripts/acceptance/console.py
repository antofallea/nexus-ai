"""Authenticated browser test with a real local checkpoint, only on loopback."""

import re
import secrets
import socket
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright

from nexus_ai.api import create_app
from nexus_ai.schema import Policy


def main():
    key = secrets.token_urlsafe(32)
    policy = Policy.load("configs/forge.toml")
    if any(r.backend != "forge" for r in policy.routes):
        raise ValueError("only local inference allowed")
    with socket.socket() as sock, tempfile.TemporaryDirectory() as state:
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        cfg = uvicorn.Config(
            create_app(policy, state=state, token=key), log_level="error", ws="none"
        )
        server = uvicorn.Server(cfg)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.02)
            assert server.started
            with sync_playwright() as pw:
                browser = pw.chromium.launch()
                page = browser.new_page(viewport={"width": 1360, "height": 920})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                page.get_by_text("Key required", exact=True).wait_for()
                page.get_by_role("button", name="API key", exact=True).click()
                page.get_by_label("Gateway key", exact=True).fill(key)
                page.get_by_role("button", name="Connect", exact=True).click()
                page.get_by_text("Connected", exact=True).wait_for()
                page.locator("#prompt").fill("What is 4 + 3?")
                page.locator("summary").click()
                page.get_by_label("Integer only").check()
                page.get_by_role("button", name="Run request").click()
                page.locator("pre").wait_for(timeout=90000)
                result = page.locator("pre").inner_text()
                assert re.fullmatch(r"-?[0-9]+", result)
                page.set_viewport_size({"width": 370, "height": 840})
                page.get_by_role("button", name="Run request").click()
                page.get_by_text("Cache · exact", exact=True).wait_for()
                assert page.locator("pre").inner_text() == result
                assert page.evaluate("document.documentElement.scrollWidth") <= 370
                assert not errors, errors
                page.reload()
                page.get_by_text("Key required", exact=True).wait_for()
                browser.close()
            print(
                "Console passed: authentication, integer reply, mobile cache reuse, key cleared on reload"
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
