# Cloudflare 优选 IP 本地工具

## 如何使用

### 1. 一键启动（推荐）

双击或在 PowerShell 中运行：

```bat
start.bat
```

脚本会自动安装缺失依赖、寻找高位可用端口、启动后端和前端，并打开浏览器。

停止服务：

```bat
stop.bat
```

实际端口会写入：

```text
data/runtime/ports.txt
```

### 2. 手动安装依赖

后端：

```powershell
cd D:\cloudflare-tools
python -m pip install -r backend\requirements.txt
```

前端：

```powershell
cd D:\cloudflare-tools\frontend
npm install
```

### 3. 手动开发模式运行

启动后端：

```powershell
cd D:\cloudflare-tools
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

另开一个终端启动前端：

```powershell
cd D:\cloudflare-tools\frontend
npm run dev
```

浏览器打开 Vite 输出的地址，一般是：

```text
http://127.0.0.1:5173/
```

如果后端不使用 `8000`，前端开发代理可通过环境变量指定：

```powershell
cd D:\cloudflare-tools\frontend
$env:VITE_BACKEND_URL="http://127.0.0.1:18000"
npm run dev
```

### 4. 手动生产模式运行

先构建前端：

```powershell
cd D:\cloudflare-tools\frontend
npm run build
```

再启动后端：

```powershell
cd D:\cloudflare-tools
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

浏览器打开：

```text
http://127.0.0.1:8000/
```

## 项目功能

这是一个本地 Web 版 Cloudflare 优选 IP 工具，用于扫描 Cloudflare IP、按地区筛选、下载测速和导出结果。

主要功能：

- IPv4 / IPv6 延迟扫描。
- Cloudflare 常见 HTTPS 端口选择：`443 / 2053 / 2083 / 2087 / 2096 / 8443`。
- 扫描数量按所有端口合计计算。
- 支持延迟上限过滤。
- 扫描完成后显示地区统计，例如 `HKG（香港）: 30个IP`。
- 支持规则筛选，规则保存在 `config/rules.json`。
- 支持全量测速、当前规则测速、指定地区测速。
- 支持下载速度下限过滤。
- 支持导出 CSV 完整结果。
- 支持导出 TXT 纯 IP 列表，每行一个 IP。
- 前端可全屏编辑规则并同步写入规则文件。

## 扫描和测速流程

推荐流程：

1. 选择端口，默认只选 `443`。
2. 设置扫描数量、并发线程、延迟上限。
3. 可选填写地区码，例如：`HKG,SIN,TPE,NRT,KIX`。为空则不过滤地区。
4. 点击 `IPv4 延迟扫描` 或 `IPv6 延迟扫描`。
5. 根据地区统计调整规则或指定地区。
6. 选择测速方式：
   - `全量测速`：对当前扫描结果测速，可受“测速前 N 个”限制。
   - `当前规则测速`：先应用当前规则，再测速，不受“测速前 N 个”限制。
   - `指定地区测速`：只测速手动填写的地区，可受“测速前 N 个”限制。
7. 按需导出 CSV 或 TXT。

## 规则文件

规则文件路径：

```text
config/rules.json
```

默认规则：

```json
{
  "version": 1,
  "active": "hk-jp-sg-default",
  "rules": [
    {
      "id": "hk-jp-sg-default",
      "name": "港日新默认",
      "regions": ["HKG", "SIN", "TPE", "NRT", "KIX"],
      "quota": {
        "HKG": "all",
        "SIN": "all",
        "TPE": "all",
        "NRT": "all",
        "KIX": "all"
      }
    }
  ]
}
```

`quota` 支持：

- `"all"`：保留该地区全部结果。
- 数字：按延迟从低到高取前 N 个。例如 `"HKG": 50`。

如果某地区实际数量少于规则数量，会保留实际全部数量。

## 导出说明

- `导出 CSV`：导出当前表格完整结果，包含 IP、端口、地区码、地区、延迟、下载速度等字段。
- `导出 IP TXT`：只导出当前表格中的 IP，每行一个，自动去重并保持当前排序。

导出文件运行时生成在：

```text
data/exports/
```

该目录不会提交到 Git。

## 技术栈

- 后端：FastAPI / Python / asyncio / socket TLS SNI。
- 前端：Vue 3 / TypeScript / Vite / Element Plus。

## 目录结构

```text
backend/              FastAPI 后端
backend/app/scanner.py 扫描、地区识别、下载测速
backend/app/tasks.py   任务管理与导出
config/rules.json      默认规则文件
frontend/             Vue 前端
frontend/src/App.vue   主页面
frontend/public/       静态资源，例如 favicon
```
