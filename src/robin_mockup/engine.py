from __future__ import annotations

import base64
import hashlib
import io
import json
import mimetypes
import os
import re
import secrets
import threading
import time
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image

DEFAULT_PROJECT = "https://chatgpt.com/g/g-p-69ef2502d94081919014e685fe0d404b-robin-for-matchesxiang-mu/c/6aa0e81f-2d7c-83e9-bc4a-0e185d461135"
DEFAULT_PROMPT = "第一张图片是设计图，后续图片是空白产品样机。请将第一张图的设计应用到后续样机的产品表面，保留产品形状、摄影角度、光影和背景，生成真实的产品效果图。"
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_IMAGE = 20 * 1024 * 1024


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def project_url(value: str) -> str:
    value = value.strip().rstrip("/")
    parsed = urlparse(value)
    if (parsed.scheme != "https" or parsed.netloc != "chatgpt.com"
            or not re.fullmatch(r"(?:/g/[\w-]+)?/c/[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", parsed.path)
            or parsed.query or parsed.fragment):
        raise ValueError("请输入包含 /c/对话ID 的 ChatGPT 对话链接（支持项目内对话）；不再使用 /project 链接")
    return value


def file_record(path: Path) -> dict:
    data = path.read_bytes()
    if not data or len(data) > MAX_IMAGE:
        raise ValueError(f"{path.name} 为空或超过本工具单图 20 MB 限制")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in {"PNG", "JPEG", "WEBP"}:
                raise ValueError("仅支持 PNG、JPEG、WebP")
            im.verify()
    except Exception as exc:
        raise ValueError(f"图片无法读取：{path.name}（{exc}）") from exc
    return {"path": str(path.resolve()), "name": path.name,
            "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def scan_images(folder: str) -> list[dict]:
    if not folder.strip() or not Path(folder).is_dir():
        raise ValueError(f"文件夹不存在：{folder or '未选择'}")
    paths = [p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS]
    def natural(p):
        return [int(x) if x.isdigit() else x.casefold() for x in re.split(r"(\d+)", p.name)]
    records = [file_record(p) for p in sorted(paths, key=natural)]
    if not records:
        raise ValueError(f"文件夹里没有 PNG / JPG / WebP 图片：{folder}")
    return records


class QueueEngine:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.lock = threading.RLock()
        self.path = self.root / "queue.json"
        self.root.mkdir(parents=True, exist_ok=True)
        token_file = self.root / "pairing.txt"
        if not token_file.exists():
            token_file.write_text(secrets.token_urlsafe(32), encoding="ascii")
        self.token = token_file.read_text(encoding="ascii").strip()
        self.jobs = []
        if self.path.exists():
            try:
                self.jobs = json.loads(self.path.read_text(encoding="utf-8"))["jobs"]
            except (ValueError, KeyError) as exc:
                raise ValueError(f"进度文件损坏，请先备份后检查：{self.path}") from exc
        self.running = False
        self.owner = None
        self.heartbeat = 0.0
        self.started_at = 0.0
        self.last_claim = 0.0
        self.activity = 0.0
        self.connection_hint = "Edge 未连接，请打开连接器"
        self.extension_version = None
        self.logs = []
        for job in self.jobs:
            if job["status"] == "running":
                job["status"] = "attention"
                job["message"] = "上次运行中断；继续会检查原对话，不会自动重复发送"

    def log(self, text):
        with self.lock:
            self.logs.append(time.strftime("%H:%M:%S ") + text)
            self.logs = self.logs[-400:]
            with (self.root / "activity.log").open("a", encoding="utf-8") as stream:
                stream.write(time.strftime("%Y-%m-%d ") + self.logs[-1] + "\n")

    def save(self):
        with self.lock:
            atomic_json(self.path, {"version": 1, "jobs": self.jobs})

    def snapshot(self):
        with self.lock:
            return {"running": self.running, "connected": time.monotonic() - self.heartbeat < 12,
                    "jobs": deepcopy(self.jobs), "logs": self.logs[:], "owner": self.owner,
                    "connection_hint": self.connection_hint, "extension_version": self.extension_version}

    def watchdog(self):
        with self.lock:
            if not self.running:
                return
            now = time.monotonic()
            active = next((j for j in self.jobs if j["status"] == "running"), None)
            reason = None
            if now - max(self.heartbeat, self.started_at) > 20:
                reason = "Edge 连接中断：请打开连接器，检查连接状态，再点击开始 / 继续"
            elif not active and now - max(self.last_claim, self.started_at) > 25:
                reason = "Edge 已连接但未领取任务：请刷新连接器控制页后重新连接"
            elif active and active["phase"] == "new" and not active.get("tab_id") and now - self.activity > 30:
                reason = "Edge 已领取任务，但打开标签页超过 30 秒未响应；请检查 Edge 后继续"
            if reason:
                self.running = False
                self.connection_hint = reason
                if active:
                    active.update(status="attention", message=reason)
                self.save()
                self.log(reason)

    def prepare(self, config):
        # Expensive scans happen outside the GUI thread and before changing the queue.
        project = project_url(config["project"])
        prompt = config["prompt"].strip()
        if not prompt:
            raise ValueError("请填写提示词")
        designs, mockups = scan_images(config["design_dir"]), scan_images(config["mockup_dir"])
        if not config["output_dir"].strip():
            raise ValueError("请选择保存目录")
        output = Path(config["output_dir"]).resolve()
        sources = {Path(config[k]).resolve() for k in ("design_dir", "mockup_dir")}
        if output in sources:
            raise ValueError("保存目录不能与设计图或样机图目录相同")
        output.mkdir(parents=True, exist_ok=True)
        probe = output / f".robin-write-{secrets.token_hex(6)}"
        with probe.open("xb") as stream:
            stream.write(b"ok")
        probe.unlink()
        timeout = int(config.get("timeout", 1200))
        delay = int(config.get("delay", 15))
        if not 60 <= timeout <= 7200 or not 0 <= delay <= 600:
            raise ValueError("等待时间为 60–7200 秒，任务间隔为 0–600 秒")
        result = []
        with self.lock:
            if self.running or any(j["status"] == "running" for j in self.jobs):
                raise ValueError("请等待当前任务结束或停止后再创建队列")
            old = {j["id"]: j for j in self.jobs}
            for design in designs:
                identity = [design, mockups, project, prompt, str(output)]
                key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20]
                if key in old:
                    job = deepcopy(old[key])
                    if job["status"] == "done" and not all(Path(p).is_file() for p in job["results"]):
                        job.update(status="attention", phase="waiting", message="结果文件缺失；继续可从原对话重新下载")
                else:
                    job = {"id": key, "design": design, "mockups": mockups, "project": project,
                           "prompt": prompt.replace("{设计图文件名}", design["name"]),
                           "output": str(output), "status": "queued", "phase": "new",
                           "message": "等待处理", "results": [], "url": "", "tab_id": None}
                job.update(timeout=timeout, delay=delay, expected=int(config.get("expected", len(mockups))),
                           numbered=bool(config.get("numbered", True)))
                result.append(job)
            self.jobs = result
            self.save()
            self.log(f"队列已就绪：{len(designs)} 张设计图，每张搭配 {len(mockups)} 张样机")
        return len(result)

    def start(self):
        with self.lock:
            if not self.jobs:
                raise ValueError("请先扫描文件夹，创建任务队列")
            for j in self.jobs:
                if j["status"] == "attention":
                    j.update(status="queued", message="等待恢复")
            self.running = True
            self.started_at = time.monotonic()
            self.save()
            if time.monotonic() - self.heartbeat < 12:
                self.log("已开始；Edge 已连接，正在请求领取任务")
            else:
                self.log("等待 Edge 连接；请在连接器页面点击连接，20 秒未连接会暂停并提示")

    def pause(self):
        with self.lock:
            self.running = False
            self.log("已暂停；不会继续上传或发送，已发出的生成可能仍在网页上进行")

    def reset_selected(self, key):
        with self.lock:
            if self.running or any(j["status"] == "running" for j in self.jobs):
                raise ValueError("请先暂停并等待当前任务停止")
            job = self._job(key)
            job.update(status="queued", phase="new", message="等待重新生成", tab_id=None, url="", results=[])
            job.pop("submitted_at", None)
            job.pop("result_dir", None)
            job.pop("baseline", None)
            job.pop("sent_user_id", None)
            # A fresh output suffix avoids overwriting the previous generation.
            job["attempt"] = job.get("attempt", 0) + 1
            self.save()

    def _job(self, key):
        for job in self.jobs:
            if job["id"] == key:
                return job
        raise ValueError("任务不存在")

    def _authorized_job(self, data, allow_paused=False):
        if data.get("client") != self.owner or not self.owner:
            raise ValueError("此扩展控制页未取得队列控制权")
        job = self._job(data.get("job"))
        if job["status"] != "running":
            raise ValueError("该任务没有运行")
        if not self.running and not allow_paused:
            raise ValueError("任务已暂停")
        return job

    def dispatch(self, route, data):
        with self.lock:
            if route == "/heartbeat":
                if data.get("protocol") != 7:
                    hint = "Edge 仍在运行旧版连接器，请在扩展管理页重新加载 ROBIN（需要 0.1.7 或更新版）"
                    if self.connection_hint != hint:
                        self.connection_hint = hint
                        self.log(hint)
                    raise ValueError(hint)
                client = data.get("client")
                if not isinstance(client, str) or not 8 <= len(client) <= 100:
                    raise ValueError("无效控制页标识")
                if self.owner != client or (self.owner and time.monotonic() - self.heartbeat >= 30):
                    if self.owner and time.monotonic() - self.heartbeat < 30:
                        raise ValueError("已有另一个 Edge 控制页连接，请关闭重复控制页")
                    # A lost controller must not silently hand an in-flight send to another one.
                    for job in self.jobs:
                        if job["status"] == "running":
                            job.update(status="attention", message="扩展连接中断，请点击继续检查原对话")
                            self.running = False
                    self.owner = client
                    self.save()
                    self.log("Edge 连接器已连接")
                self.heartbeat = time.monotonic()
                self.extension_version = data.get("version", "0.1.7")
                self.connection_hint = "Edge 已连接"
                return {"running": self.running}
            if route == "/diagnostics":
                return self.snapshot()
            if route == "/claim":
                if data.get("client") != self.owner:
                    raise ValueError("请先连接桌面工具")
                if not self.running:
                    return {"job": None}
                if any(j["status"] == "running" for j in self.jobs):
                    return {"job": None}
                job = next((j for j in self.jobs if j["status"] == "queued"), None)
                if not job:
                    self.running = False
                    return {"job": None}
                job.update(status="running", message="Edge 已领取任务")
                self.last_claim = self.activity = time.monotonic()
                job["claimed_at"] = time.time()
                self.save()
                self.log(f"{job['design']['name']} · Edge 已领取任务，正在打开页面")
                return {"job": deepcopy(job)}
            job = self._authorized_job(data, allow_paused=route in {"/event", "/result"})
            if route == "/asset":
                index = int(data["index"])
                files = [job["design"], *job["mockups"]]
                if not 0 <= index < len(files):
                    raise ValueError("图片索引无效")
                record = files[index]
                raw = Path(record["path"]).read_bytes()
                if hashlib.sha256(raw).hexdigest() != record["sha256"]:
                    raise ValueError(f"文件已变化，请重新扫描：{record['name']}")
                return {"name": record["name"], "mime": mimetypes.guess_type(record["name"])[0],
                        "data": base64.b64encode(raw).decode("ascii")}
            if route == "/event":
                self.activity = time.monotonic()
                action = data.get("action")
                if action == "update":
                    if not self.running:
                        raise ValueError("任务已暂停")
                    phase = data.get("phase", job["phase"])
                    if phase not in {"new", "uploading", "submitting", "waiting", "downloading"}:
                        raise ValueError("无效任务阶段")
                    phase_order = {"new": 0, "uploading": 1, "submitting": 2, "waiting": 3, "downloading": 4}
                    if phase_order[phase] < phase_order[job["phase"]]:
                        raise ValueError("已发送的任务不可自动重新提交")
                    job["phase"] = phase
                    if phase == "submitting":
                        job["submitted_at"] = time.time()
                    if "baseline" in data:
                        baseline = data["baseline"]
                        if not isinstance(baseline, dict) or not isinstance(baseline.get("user_count"), int) or baseline["user_count"] < 0:
                            raise ValueError("消息位置无效")
                        if baseline.get("last_user_id") is not None and not isinstance(baseline["last_user_id"], str):
                            raise ValueError("消息标识无效")
                        job["baseline"] = baseline
                    if "sent_user_id" in data:
                        if not isinstance(data["sent_user_id"], str) or not data["sent_user_id"]:
                            raise ValueError("发送消息标识无效")
                        job["sent_user_id"] = data["sent_user_id"]
                    if "url" in data:
                        url = urlparse(data["url"])
                        if url.scheme != "https" or url.netloc != "chatgpt.com":
                            raise ValueError("对话地址不属于 ChatGPT")
                        job["url"] = data["url"]
                    if "tab_id" in data:
                        job["tab_id"] = int(data["tab_id"])
                elif action == "attention":
                    job["status"] = "attention"
                    self.running = False
                elif action == "done":
                    expected = int(data.get("count", 0))
                    if expected < 1 or len(job["results"]) != expected or not all(Path(p).is_file() for p in job["results"]):
                        raise ValueError("生成结果尚未全部保存")
                    if job.get("expected") and job["expected"] != expected:
                        raise ValueError("生成图片数量与预期不一致")
                    job.update(status="done", phase="done")
                else:
                    raise ValueError("未知事件")
                job["message"] = str(data.get("message", job["message"]))[:1000]
                self.log(f"{job['design']['name']} · {job['message']}")
                self.save()
                return {"ok": True}
            if route == "/result":
                if job["phase"] not in {"submitting", "waiting", "downloading"}:
                    raise ValueError("任务尚未提交")
                index = int(data["index"])
                if not 0 <= index < 100:
                    raise ValueError("结果序号无效")
                raw = base64.b64decode(data["data"], validate=True)
                if not raw or len(raw) > 40 * 1024 * 1024:
                    raise ValueError("下载图片为空或超过 40 MB")
                with Image.open(io.BytesIO(raw)) as im:
                    ext = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}.get(im.format)
                    if not ext or min(im.size) < 128:
                        raise ValueError("下载内容不是有效的生成图片")
                    im.verify()
                stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(job["design"]["name"]).stem)[:65].rstrip(". ")
                if job.get("result_dir"):
                    folder = Path(job["result_dir"])
                elif job.get("numbered", True):
                    for number in range(1, 100000):
                        folder = Path(job["output"]) / f"下载图{number:02d}"
                        try:
                            folder.mkdir()
                            break
                        except FileExistsError:
                            continue
                    else:
                        raise ValueError("编号目录已满")
                    job["result_dir"] = str(folder)
                    self.save()
                else:
                    folder = Path(job["output"]) / f"{stem}__{job['id']}"
                folder.mkdir(parents=True, exist_ok=True)
                dest = folder / f"result_{job.get('attempt', 0) + 1}_{index + 1:02d}{ext}"
                # Exclusive writes + content comparison make download retries idempotent.
                if dest.exists():
                    if dest.read_bytes() != raw:
                        raise ValueError("同名结果内容不同，已保留原文件；请检查原对话")
                else:
                    temp = dest.with_suffix(".part")
                    temp.write_bytes(raw)
                    os.replace(temp, dest)
                result = str(dest)
                if result not in job["results"]:
                    job["results"].append(result)
                self.save()
                atomic_json(folder / "task.json", job)
                return {"path": result}
            raise ValueError("未知操作")
