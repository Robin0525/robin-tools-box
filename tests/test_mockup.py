import base64
import io
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest
from PIL import Image

from robin_mockup.engine import DEFAULT_PROJECT, QueueEngine, project_url, scan_images
from robin_mockup.server import start_server


def png(color="red"):
    buffer = io.BytesIO()
    Image.new("RGB", (512, 512), color).save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture
def setup(tmp_path):
    for name in ("A", "B", "output"):
        (tmp_path / name).mkdir()
    (tmp_path / "A/design2.png").write_bytes(png())
    (tmp_path / "A/design10.png").write_bytes(png("blue"))
    (tmp_path / "B/mockup.png").write_bytes(png("white"))
    engine = QueueEngine(tmp_path / "state")
    config = dict(design_dir=str(tmp_path / "A"), mockup_dir=str(tmp_path / "B"), output_dir=str(tmp_path / "output"),
                  project=DEFAULT_PROJECT, prompt="贴图 {设计图文件名}", expected=1, numbered=True)
    engine.prepare(config)
    return engine, config


def claim(engine, client="test-controller"):
    engine.dispatch("/heartbeat", {"protocol": 7, "client": client})
    engine.start()
    job = engine.dispatch("/claim", {"protocol": 7, "client": client})["job"]
    return dict(client=client, job=job["id"]), job


def submitted(engine, auth):
    engine.dispatch("/event", {**auth, "action": "update", "phase": "submitting"})
    engine.dispatch("/event", {**auth, "action": "update", "phase": "waiting", "url": "https://chatgpt.com/c/example"})


def save_result(engine, auth, index=0, color="red"):
    return engine.dispatch("/result", {**auth, "index": index, "data": base64.b64encode(png(color)).decode()})


def test_scan_natural_order_and_only_images(setup):
    engine, config = setup
    assert [j["design"]["name"] for j in engine.jobs] == ["design2.png", "design10.png"]
    assert engine.jobs[0]["prompt"] == "贴图 design2.png"
    assert len(engine.jobs[0]["mockups"]) == 1


@pytest.mark.parametrize("url", ["http://chatgpt.com/g/g-p-ab/project", "https://chatgpt.com.evil.test/g/g-p-ab/project",
                                "https://chatgpt.com@evil.test/g/g-p-ab/project", "https://chatgpt.com/c/test", DEFAULT_PROJECT + "?x=1"])
def test_reject_other_destinations(url):
    with pytest.raises(ValueError):
        project_url(url)


def test_queue_pauses_and_does_not_resend_after_restart(setup):
    engine, _ = setup
    auth, job = claim(engine)
    submitted(engine, auth)
    reopened = QueueEngine(engine.root)
    assert not reopened.running
    assert reopened.jobs[0]["status"] == "attention"
    assert reopened.jobs[0]["phase"] == "waiting"
    auth2, recovered = claim(reopened)
    assert recovered["id"] == job["id"]
    with pytest.raises(ValueError, match="不可自动重新提交"):
        reopened.dispatch("/event", {**auth2, "action": "update", "phase": "submitting"})


def test_exclusive_controller_and_claim(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    assert engine.dispatch("/claim", {"protocol": 7, "client": auth["client"]}) == {"job": None}
    with pytest.raises(ValueError, match="另一个"):
        engine.dispatch("/heartbeat", {"protocol": 7, "client": "other-controller"})
    with pytest.raises(ValueError, match="控制权"):
        engine.dispatch("/asset", {**auth, "client": "other-controller", "index": 0})


@pytest.mark.parametrize("client", ["test-controller", "replacement-controller"])
def test_stale_controller_requires_manual_resume(setup, client):
    engine, _ = setup
    auth, _ = claim(engine)
    submitted(engine, auth)
    engine.heartbeat = time.monotonic() - 31
    assert engine.dispatch("/heartbeat", {"protocol": 7, "client": client}) == {"running": False}
    assert engine.jobs[0]["status"] == "attention"
    assert engine.jobs[0]["phase"] == "waiting"


def test_pause_blocks_upload_and_send_but_preserves_download(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    submitted(engine, auth)
    engine.pause()
    with pytest.raises(ValueError, match="暂停"):
        engine.dispatch("/asset", {**auth, "index": 0})
    with pytest.raises(ValueError, match="暂停"):
        engine.dispatch("/event", {**auth, "action": "update", "phase": "waiting"})
    assert Path(save_result(engine, auth)["path"]).is_file()


def test_input_changed_after_scan_is_rejected(setup):
    engine, config = setup
    auth, _ = claim(engine)
    (Path(config["design_dir"]) / "design2.png").write_bytes(png("green"))
    with pytest.raises(ValueError, match="文件已变化"):
        engine.dispatch("/asset", {**auth, "index": 0})


def test_downloads_numbering_idempotence_and_skip_completed(setup):
    engine, config = setup
    (Path(config["output_dir"]) / "下载图01").mkdir()
    auth, _ = claim(engine)
    submitted(engine, auth)
    path = Path(save_result(engine, auth)["path"])
    assert path.parent.name == "下载图02"
    assert save_result(engine, auth)["path"] == str(path)
    assert len(engine.jobs[0]["results"]) == 1
    with pytest.raises(ValueError, match="内容不同"):
        save_result(engine, auth, color="green")
    engine.dispatch("/event", {**auth, "action": "done", "count": 1})
    engine.pause()
    engine.prepare(config)
    assert engine.jobs[0]["status"] == "done"
    auth2, job2 = claim(engine)
    assert job2["design"]["name"] == "design10.png"
    submitted(engine, auth2)
    assert Path(save_result(engine, auth2)["path"]).parent.name == "下载图03"


def test_missing_result_resumes_original_conversation(setup):
    engine, config = setup
    auth, _ = claim(engine)
    submitted(engine, auth)
    path = Path(save_result(engine, auth)["path"])
    engine.dispatch("/event", {**auth, "action": "done", "count": 1})
    engine.pause()
    path.unlink()
    engine.prepare(config)
    assert engine.jobs[0]["status"] == "attention"
    assert engine.jobs[0]["phase"] == "waiting"


def test_reject_empty_html_and_wrong_count_results(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    submitted(engine, auth)
    with pytest.raises(ValueError, match="尚未全部保存"):
        engine.dispatch("/event", {**auth, "action": "done", "count": 1})
    with pytest.raises(OSError):
        engine.dispatch("/result", {**auth, "index": 0, "data": base64.b64encode(b"<html>login</html>").decode()})
    save_result(engine, auth)
    save_result(engine, auth, index=1)
    with pytest.raises(ValueError, match="预期不一致"):
        engine.dispatch("/event", {**auth, "action": "done", "count": 2})


def test_explicit_retry_keeps_existing_files(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    submitted(engine, auth)
    path = Path(save_result(engine, auth)["path"])
    engine.dispatch("/event", {**auth, "action": "attention", "message": "review"})
    engine.reset_selected(auth["job"])
    assert path.exists()
    assert engine.jobs[0]["phase"] == "new"
    assert "result_dir" not in engine.jobs[0]


def test_no_source_folder_as_output_or_bad_images(setup):
    engine, config = setup
    with pytest.raises(ValueError, match="不能"):
        engine.prepare({**config, "output_dir": config["design_dir"]})
    (Path(config["design_dir"]) / "bad.png").write_text("not an image")
    with pytest.raises(ValueError, match="无法读取"):
        scan_images(config["design_dir"])


def test_local_server_requires_token_origin_and_host(setup):
    engine, _ = setup
    server = start_server(engine, port=0)
    url = f"http://127.0.0.1:{server.server_port}/heartbeat"
    try:
        def request(token=None, origin=None, host=None):
            headers = {"Content-Type": "application/json"}
            if token: headers["Authorization"] = "Bearer " + token
            if origin: headers["Origin"] = origin
            if host: headers["Host"] = host
            return urlopen(Request(url, data=json.dumps({"protocol": 7, "client": "test-controller"}).encode(), headers=headers), timeout=3)
        for kwargs in ({}, {"token": "wrong"}, {"token": engine.token, "origin": "https://evil.test"},
                       {"token": engine.token, "host": "evil.test"}):
            with pytest.raises(HTTPError) as error:
                request(**kwargs)
            assert error.value.code == 403
        with request(token=engine.token, origin="chrome-extension://" + "a" * 32) as response:
            assert json.load(response) == {"running": False}
    finally:
        server.shutdown(); server.server_close()


def test_watchdog_reports_disconnected_start(setup):
    engine, _ = setup
    engine.start()
    engine.started_at = time.monotonic() - 21
    engine.watchdog()
    assert not engine.running
    assert "连接中断" in engine.logs[-1]
    assert engine.jobs[0]["status"] == "queued"


def test_watchdog_reports_connected_but_no_claim(setup):
    engine, _ = setup
    engine.dispatch("/heartbeat", {"protocol": 7, "client": "test-controller"})
    engine.start()
    engine.started_at = time.monotonic() - 26
    engine.watchdog()
    assert not engine.running
    assert "未领取" in engine.logs[-1]


def test_watchdog_unblocks_hung_browser_creation_without_resending(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    engine.activity = time.monotonic() - 31
    engine.watchdog()
    assert not engine.running
    assert engine.jobs[0]["status"] == "attention"
    assert "打开标签页" in engine.logs[-1]
    engine.start()
    recovered = engine.dispatch("/claim", {"protocol": 7, "client": auth["client"]})["job"]
    assert recovered["id"] == auth["job"]


def test_logs_are_persistent_and_diagnostics_do_not_take_ownership(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    state = engine.dispatch("/diagnostics", {})
    assert state["owner"] == auth["client"]
    assert "Edge 已领取任务" in (engine.root / "activity.log").read_text(encoding="utf-8")


def test_old_extension_is_explicitly_rejected(setup):
    engine, _ = setup
    for _ in range(2):
        with pytest.raises(ValueError, match="旧版连接器"):
            engine.dispatch("/heartbeat", {"client": "old-controller"})
    assert engine.owner is None
    assert not engine.snapshot()["connected"]
    assert sum("旧版连接器" in line for line in engine.logs) == 1


@pytest.mark.parametrize("url", [DEFAULT_PROJECT, "https://chatgpt.com/c/6aa0e81f-2d7c-83e9-bc4a-0e185d461135"])
def test_accepts_regular_and_project_conversation_links(url):
    assert project_url(url + "/") == url


def test_rejects_project_landing_link():
    with pytest.raises(ValueError, match="对话链接"):
        project_url("https://chatgpt.com/g/g-p-69ef2502d94081919014e685fe0d404b-robin-for-matchesxiang-mu/project")


def test_message_boundaries_survive_restart_and_clear_on_retry(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    baseline = {"user_count": 7, "last_user_id": "old-user-id"}
    engine.dispatch("/event", {**auth, "action": "update", "phase": "submitting", "baseline": baseline})
    engine.dispatch("/event", {**auth, "action": "update", "phase": "waiting", "sent_user_id": "new-user-id"})
    recovered = QueueEngine(engine.root)
    assert recovered.jobs[0]["baseline"] == baseline
    assert recovered.jobs[0]["sent_user_id"] == "new-user-id"
    recovered.reset_selected(auth["job"])
    assert "baseline" not in recovered.jobs[0]
    assert "sent_user_id" not in recovered.jobs[0]


def test_resume_may_refresh_metadata_without_regressing_submitting_phase(setup):
    engine, _ = setup
    auth, _ = claim(engine)
    baseline = {"user_count": 0, "last_user_id": None}
    engine.dispatch("/event", {**auth, "action": "update", "phase": "submitting", "baseline": baseline})
    engine.dispatch("/event", {**auth, "action": "update", "url": DEFAULT_PROJECT, "tab_id": 42,
                               "message": "恢复时重新打开对话"})
    assert engine.jobs[0]["phase"] == "submitting"
    assert engine.jobs[0]["tab_id"] == 42
    engine.dispatch("/event", {**auth, "action": "update", "phase": "waiting", "sent_user_id": "conversation-turn-2"})
    with pytest.raises(ValueError, match="不可自动重新提交"):
        engine.dispatch("/event", {**auth, "action": "update", "phase": "uploading"})
