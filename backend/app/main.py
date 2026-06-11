import asyncio

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import ROOT_DIR
from .models import ResultActionRequest, RulesFile, ScanRequest
from .rules import rule_store
from .tasks import manager

app = FastAPI(title="Cloudflare 优选 IP 本地工具")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/rules")
def get_rules():
    return rule_store.rules

@app.put("/api/rules")
def save_rules(rules: RulesFile):
    return rule_store.save(rules)

@app.post("/api/rules/reload")
def reload_rules():
    return rule_store.reload()

@app.get("/api/rules/active")
def active_rule():
    rule = rule_store.active_rule()
    if not rule:
        raise HTTPException(404, "没有可用规则")
    return rule

@app.post("/api/scan/start")
async def start_scan(request: ScanRequest):
    task = manager.start(request)
    return task.status

@app.post("/api/scan/{task_id}/stop")
async def stop_scan(task_id: str):
    task = await manager.stop(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task.status

@app.get("/api/scan/{task_id}/status")
def scan_status(task_id: str):
    task = manager.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task.status

@app.get("/api/results/{task_id}")
def scan_results(task_id: str):
    task = manager.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task.results

@app.post("/api/results/{task_id}/filter")
async def filter_results(task_id: str, request: ResultActionRequest):
    task = await manager.filter_results(task_id, request)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task.results

@app.post("/api/results/{task_id}/speedtest")
async def speed_test(task_id: str, request: ResultActionRequest):
    task = await manager.speed_test(task_id, request)
    if not task:
        raise HTTPException(404, "任务不存在")
    return task.results

@app.get("/api/export/{task_id}")
def export(task_id: str):
    task = manager.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    path = manager.export_csv(task_id)
    return FileResponse(path, filename=path.name)

@app.get("/api/export/{task_id}/ips")
def export_ips(task_id: str):
    task = manager.get(task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    path = manager.export_ips_txt(task_id)
    return FileResponse(path, filename=path.name, media_type="text/plain")

@app.websocket("/ws/scan/{task_id}")
async def scan_ws(websocket: WebSocket, task_id: str):
    await websocket.accept()
    task = manager.get(task_id)
    if not task:
        await websocket.send_json({"type": "error", "message": "任务不存在"})
        await websocket.close()
        return
    queue = asyncio.Queue()
    task.subscribers.append(queue)
    try:
        for event in task.events:
            await websocket.send_json(event)
        while True:
            event = await queue.get()
            await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        if queue in task.subscribers:
            task.subscribers.remove(queue)

frontend_dist = ROOT_DIR / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str = ""):
        index = frontend_dist / "index.html"
        return FileResponse(index)
