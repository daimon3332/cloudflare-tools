import asyncio
import csv
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from .config import EXPORT_DIR
from .models import ResultActionRequest, ScanRequest, ScanResult, TaskStatus
from .scanner import Scanner, apply_rule, measure_download_speed

@dataclass
class ScanTask:
    id: str
    request: ScanRequest
    status: TaskStatus
    raw_results: list[ScanResult] = field(default_factory=list)
    results: list[ScanResult] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    subscribers: list[asyncio.Queue] = field(default_factory=list)
    stop_event: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None

class TaskManager:
    def __init__(self):
        self.tasks: dict[str, ScanTask] = {}

    async def publish(self, task: ScanTask, event: dict):
        task.events.append(event)
        if event.get("type") == "progress":
            task.status.current = event.get("current", task.status.current)
            task.status.total = event.get("total", task.status.total)
            task.status.available = event.get("available", task.status.available)
            task.status.speed = event.get("speed", task.status.speed)
            task.status.message = event.get("message", task.status.message)
        elif event.get("message"):
            task.status.message = event["message"]
        for queue in list(task.subscribers):
            await queue.put(event)

    def start(self, request: ScanRequest) -> ScanTask:
        task_id = str(uuid.uuid4())
        item = ScanTask(
            id=task_id,
            request=request,
            status=TaskStatus(id=task_id, state="running", message="任务已启动"),
        )
        self.tasks[task_id] = item
        item.task = asyncio.create_task(self._run(item))
        return item

    async def _run(self, item: ScanTask):
        try:
            scanner = Scanner(item.request, lambda event: self.publish(item, event), item.stop_event)
            item.raw_results = await scanner.run()
            item.results = list(item.raw_results)
            item.status.state = "stopped" if item.stop_event.is_set() else "finished"
            await self.publish(item, {"type": "done", "state": item.status.state, "message": "任务结束"})
        except Exception as exc:
            item.status.state = "error"
            await self.publish(item, {"type": "error", "message": str(exc)})

    async def stop(self, task_id: str):
        item = self.tasks.get(task_id)
        if item:
            item.stop_event.set()
            item.status.state = "stopping"
            await self.publish(item, {"type": "log", "message": "正在停止任务"})
        return item

    def get(self, task_id: str):
        return self.tasks.get(task_id)

    def select_results(self, item: ScanTask, request: ResultActionRequest) -> list[ScanResult]:
        if request.scope == "all":
            selected = list(item.raw_results)
        elif request.scope == "rule":
            scan_request = item.request.model_copy(update={"rule_id": request.rule_id})
            selected = apply_rule(item.raw_results, scan_request)
        else:
            allow = {code.upper() for code in request.regions}
            selected = [result for result in item.raw_results if result.iata_code.upper() in allow]
        selected = sorted(selected, key=lambda result: result.latency)
        return selected[: request.limit] if request.limit and request.scope != "rule" else selected

    async def filter_results(self, task_id: str, request: ResultActionRequest):
        item = self.tasks.get(task_id)
        if not item:
            return None
        item.results = self.select_results(item, request)
        await self.publish(item, {"type": "done", "state": item.status.state, "message": f"已筛选结果：{len(item.results)} 个"})
        return item

    async def speed_test(self, task_id: str, request: ResultActionRequest):
        item = self.tasks.get(task_id)
        if not item:
            return None
        item.results = self.select_results(item, request)
        total = len(item.results)
        speed_limit = request.speed_limit or 0
        await self.publish(item, {"type": "log", "message": f"开始下载测速：{total} 个，下载速度下限 {speed_limit} MB/s"})
        if not total:
            return item
        passed: list[ScanResult] = []
        dropped = 0
        for index, result in enumerate(item.results, 1):
            result.download_speed = await measure_download_speed(result.ip, result.port)
            result.test_type = "延迟+测速"
            if speed_limit <= 0 or (result.download_speed or 0) >= speed_limit:
                passed.append(result)
            else:
                dropped += 1
            if index % 5 == 0 or index == total:
                await self.publish(item, {"type": "log", "message": f"下载测速 {index}/{total}"})
        item.results = passed
        item.results.sort(key=lambda result: (-(result.download_speed or 0), result.latency))
        if dropped:
            await self.publish(item, {"type": "log", "message": f"已过滤低于下载速度下限的结果：{dropped} 个"})
        await self.publish(item, {"type": "done", "state": item.status.state, "message": "下载测速完成"})
        return item

    def export_csv(self, task_id: str) -> Path:
        item = self.tasks[task_id]
        path = EXPORT_DIR / f"scan-{task_id}.csv"
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=["IP", "端口", "地区码", "地区", "延迟(ms)", "下载速度(MB/s)", "类型", "扫描时间"])
            writer.writeheader()
            for result in item.results:
                writer.writerow({
                    "IP": result.ip,
                    "端口": result.port,
                    "地区码": result.iata_code,
                    "地区": result.region,
                    "延迟(ms)": f"{result.latency:.2f}",
                    "下载速度(MB/s)": "" if result.download_speed is None else f"{result.download_speed:.2f}",
                    "类型": result.test_type,
                    "扫描时间": result.scan_time,
                })
        return path

    def export_ips_txt(self, task_id: str) -> Path:
        item = self.tasks[task_id]
        path = EXPORT_DIR / f"ips-{task_id}.txt"
        seen: set[str] = set()
        lines: list[str] = []
        for result in item.results:
            if result.ip in seen:
                continue
            seen.add(result.ip)
            lines.append(result.ip)
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        return path

manager = TaskManager()
