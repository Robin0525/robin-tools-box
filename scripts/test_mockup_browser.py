"""Isolated extension test. All ChatGPT URLs are fulfilled locally; no uploads leave this process.

Requires playwright and its Chromium runtime. This is an application integration
test, not automation of the user's browser session.
"""
import base64
import io
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from robin_mockup.engine import DEFAULT_PROJECT, QueueEngine
from robin_mockup.server import start_server


def main():
    with tempfile.TemporaryDirectory(prefix="robin-mockup-browser-") as tmp:
        folder = Path(tmp)
        for name in ("A", "B", "out"):
            (folder / name).mkdir()
        outputs = []
        images = []
        for color in ("#2f8077", "#ee7733", "#7733ee", "#3377ee"):
            buffer = io.BytesIO()
            Image.new("RGB", (512, 512), color).save(buffer, "PNG")
            outputs.append(buffer.getvalue())
            images.append("data:image/png;base64," + base64.b64encode(outputs[-1]).decode())
        raw = outputs[0]
        (folder / "A/design.png").write_bytes(raw)
        (folder / "A/design2.png").write_bytes(raw)
        for index in range(1, 5):
            (folder / f"B/mockup{index}.png").write_bytes(raw)
        engine = QueueEngine(folder / "state")
        engine.prepare(dict(design_dir=str(folder / "A"), mockup_dir=str(folder / "B"), output_dir=str(folder / "out"),
                            project=DEFAULT_PROJECT, prompt="test prompt\n精确贴图，不要裁切。", timeout=90, delay=0, expected=1))
        expected_names = [job["design"]["name"] for job in engine.jobs]
        server = start_server(engine, port=0)
        try:
            with sync_playwright() as playwright:
                print("Launching isolated Chromium with extension", flush=True)
                extension = folder / "extension"
                shutil.copytree(ROOT / "src/robin_mockup/extension", extension)
                runner = extension / "runner.js"
                runner.write_text(runner.read_text(encoding="utf-8").replace("127.0.0.1:18791", f"127.0.0.1:{server.server_port}"), encoding="utf-8")
                context = playwright.chromium.launch_persistent_context(str(folder / "browser"), channel="chromium", headless=True,
                    args=[f"--disable-extensions-except={extension}", f"--load-extension={extension}",
                          "--host-resolver-rules=MAP chatgpt.com ~NOTFOUND"])
                requests = []
                fixture = (ROOT / "tests/fixtures/mockup_chat.html").read_text(encoding="utf-8")
                fixture = fixture.replace("<script>", "<script>window.TEST_IMAGES=" + json.dumps(images) + ";window.TEST_PROMPT=" + json.dumps("test prompt\n精确贴图，不要裁切。") + ";")
                def fulfill(route):
                    requests.append(route.request.url)
                    print("Fixture intercepted:", route.request.url, flush=True)
                    if route.request.url == DEFAULT_PROJECT:
                        route.fulfill(status=200, content_type="text/html", body=fixture)
                    else:
                        route.fulfill(status=404, body="Unexpected navigation")
                context.route("https://chatgpt.com/**", fulfill)
                worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
                print("Extension service worker ready", flush=True)
                extension_id = worker.url.split("/")[2]
                control = context.new_page()
                errors = []
                control.on("pageerror", lambda error: errors.append(str(error)))
                control.goto(f"chrome-extension://{extension_id}/controller.html")
                control.locator("#token").fill(engine.token)
                control.locator("#connect").click()
                expect(control.locator("#status")).to_contain_text("已连接")
                created_tasks = []
                context.on("page", lambda page: created_tasks.append(page))
                print("Desktop pairing verified; starting fixture job", flush=True)
                with engine.lock:
                    engine.jobs[0].update(status="attention", phase="submitting",
                                          baseline={"user_count": 0, "last_user_id": None},
                                          submitted_at=time.time(), url=DEFAULT_PROJECT)
                    engine.save()
                engine.start()
                original_owner = engine.owner
                paused = False
                resumed = False
                refreshed = False
                closed = False
                driver = control
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    driver.wait_for_timeout(500)
                    engine.watchdog()
                    job = engine.snapshot()["jobs"][0]
                    if job["phase"] == "waiting" and not paused:
                        engine.pause()
                        paused = True
                    if paused and not resumed and job["status"] == "attention":
                        engine.start()
                        resumed = True
                        continue
                    if resumed and job["phase"] == "waiting" and not refreshed:
                        control.reload()
                        refreshed = True
                    elif refreshed and not closed:
                        driver = context.new_page()
                        control.close()
                        closed = True
                    jobs = engine.snapshot()["jobs"]
                    if all(j["status"] == "done" for j in jobs) or any(j["status"] == "attention" for j in jobs):
                        break
                jobs = engine.snapshot()["jobs"]
                job = jobs[0]
                if closed:
                    control = context.new_page()
                    control.goto(f"chrome-extension://{extension_id}/controller.html")
                    expect(control.locator("#status")).to_contain_text("已连接")
                if not all(j["status"] == "done" for j in jobs):
                    print("Intercepted requests:", requests, flush=True)
                    print("Failure job:", json.dumps(job, ensure_ascii=True), flush=True)
                    print("Pages:", [(p.url, p.locator('body').inner_text()[:300]) for p in context.pages], flush=True)
                    print("Adapter:", control.evaluate("async id => { try { return await chrome.tabs.sendMessage(id, {robin:true,command:'snapshot'}); } catch(e) { return String(e); } }", job["tab_id"]), flush=True)
                    print("HTML:", context.pages[-1].content()[:2000], flush=True)
                assert job["status"] == "done", (job["message"], control.locator("#log").inner_text(), errors)
                assert all(j["status"] == "done" for j in jobs), [(j["status"], j["message"]) for j in jobs]
                task = next(p for p in context.pages if p.url == DEFAULT_PROJECT)
                history = task.evaluate("fixtureHistory")
                assert len(history) == 1
                assert len(jobs[0]["results"]) == 1
                assert Path(jobs[0]["results"][0]).read_bytes() == outputs[1], "Recover only the already-generated reply"
                assert jobs[0]["sent_user_id"] == "conversation-turn-2"
                for index, (saved, observed) in enumerate(zip(jobs[1:], history), start=1):
                    assert len(saved["results"]) == 1
                    assert Path(saved["results"][0]).read_bytes() == outputs[index + 1], "Only this turn's image should be saved"
                    assert observed["uploads"] == [expected_names[index], "mockup1.png", "mockup2.png", "mockup3.png", "mockup4.png"], observed
                    assert observed["prompt"] == "test prompt\n精确贴图，不要裁切。"
                    assert observed["order"] == ["upload:" + name for name in observed["uploads"]] + ["send"]
                    assert saved["sent_user_id"] == f"conversation-turn-{2 + index * 2}"
                assert task.evaluate("fixture.sends") == 1, "Resuming must never resend the request"
                assert task.evaluate("fixture.wrongUploads") == 0, "Never use an unrelated file input outside the composer"
                assert requests == [DEFAULT_PROJECT], "Open provided conversation once and reuse for the batch"
                assert len([p for p in created_tasks if p.url.startswith("https://chatgpt.com/")]) == 1
                assert task.locator('article[data-testid^="conversation-turn-"]').count() == 6, "Keep previous history"
                assert paused and resumed
                assert refreshed and closed
                assert engine.owner == original_owner, "Refreshing the controller must not change queue ownership"
                # The user's uploaded image in the user role must not be downloaded as a result.
                assert len(job["results"]) == 1
                assert requests and all(url.startswith("https://chatgpt.com/") for url in requests)
                assert not errors, errors
                out = ROOT / "output/playwright"
                out.mkdir(parents=True, exist_ok=True)
                control.screenshot(path=str(out / "mockup-controller.png"), full_page=True)
                print("PASS: recovers a 0.1.4 already-generated turn without resend, then processes the next task with preserved history, correct per-turn images, pause/resume, controller close, exact upload order and prompt")
                print("All ChatGPT requests were fulfilled by a local fixture. No real ChatGPT generation was performed.")
                context.close()
        finally:
            server.shutdown(); server.server_close()


if __name__ == "__main__":
    main()
