# GlossDesk 上云部署说明（华为云）

本目录提供一个 **Flask + ECharts 可视化 Demo**（`webapp/`），可独立部署到华为云，
用于满足赛题"作品部署在华为云 + 可视化 Demo 页面展示核心功能与交互流程"的要求。

## 1. 架构与部署形态

```
[浏览器] ── HTTP ──> [Flask Web 服务 (ECS/CCE 容器)] 
                         ├── /            可视化 Demo 页（上传截图 / 内置示例）
                         ├── /api/process 在线试用：OCR(本地) + 选择性翻译 + 覆盖合成
                         └── /api/stats   指标看板数据（ECharts）
                     翻译源可切换：
                       - mymemory（免费在线，默认可直接用）
                       - maas：华为云 MaaS（OpenAI 兼容），配置环境变量后启用
```

桌面客户端（`glossdesk` 包 + `main.py`）与本 Web 服务共用同一套 OCR / 选择性翻译 / 渲染逻辑。

## 2. 配置华为云 MaaS（可选，推荐用于正式演示）

在华为云 ModelArts Studio（MaaS）开通/部署一个模型服务，拿到 OpenAI 兼容的
`base_url` 与 `API Key`，设置环境变量（不要写进代码）：

```bat
set GLOSSDESK_MAAS_ENDPOINT=https://<maas-host>/v1
set GLOSSDESK_MAAS_API_KEY=sk-xxxxxxxx
set GLOSSDESK_MAAS_MODEL=your-model-name
```

未配置时自动回退到 mymemory 免费翻译，演示不会中断。

## 3. 本地运行

```bat
set PY="D:\PyCharm 2025.1.3.1\python.exe"
%PY% -m pip install -r webapp/requirements-web.txt
%PY% -m flask --app webapp.app run --host 0.0.0.0 --port 8000
```
浏览器打开 http://localhost:8000 ，点"使用内置示例"或上传英文软件截图即可。

## 4. 容器化部署到华为云（ECS 或 CCE）

```bash
docker build -t glossdesk-web -f Dockerfile .
docker run -d -p 8000:8000 \
  -e GLOSSDESK_WEB_BACKEND=maas \
  -e GLOSSDESK_MAAS_ENDPOINT=https://<maas-host>/v1 \
  -e GLOSSDESK_MAAS_API_KEY=sk-xxxx \
  glossdesk-web
```

- **ECS**：登录 ECS 后 `docker run`（如上），安全组放行 8000；或用 CodeArts Deploy 一键部署。
- **CCE**：`docker tag` 后 `docker push` 到 SWR，在 CCE 创建 Deployment + Service + Ingress。
- **CodeArts**：用代码智能体生成 Dockerfile/流水线，构建镜像推 SWR，部署到 CCE。

## 5. 与赛题的对应关系

| 赛题要求 | 本 Demo 的落地 |
|---|---|
| 作品部署在华为云 | 容器化 Web 服务部署 ECS/CCE |
| 可视化 Demo 页 | `/` 页面：在线试用 + 结果图 + 指标看板（ECharts） |
| 体现华为云产品价值 | 翻译走华为云 MaaS；部署在华为云 |
| 使用 CodeArts 全流程 | 见主 README 的 CodeArts 使用说明 |
| 入选后开源 | 源码 + Dockerfile + 本文档 + README 一并开源 |

> 若赛题要求 RDS/Redis：可将"翻译历史/术语库"落 RDS(MySQL)、"译文缓存"落 DCS(Redis)，
> 在 `webapp/app.py` 的 `process()` 中接入即可（本 Demo 默认用进程内缓存，便于快速演示）。
