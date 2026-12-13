# GlossDesk（技术可行性原型）

给任意英文桌面软件窗口"实时盖一层中文"的最小可运行原型：**抓帧 → OCR → 翻译 → 原位覆盖**。
用于验证核心链路（尤其 OCR 准确率、覆盖对齐、端到端延迟），是 GlossDesk 产品的第一步技术验证。

## 结构

```
glossdesk/
  main.py                 # 入口（argparse）
  requirements.txt
  glossdesk/
    config.py             # 配置
    capture.py            # 窗口枚举 / 取窗口矩形 / 截屏（ctypes + mss）
    ocr.py                # OCR 引擎（RapidOCR，可切换后端）
    translate.py          # 翻译后端（echo / mymemory / maas 预留）
    pipeline.py           # 抓帧→OCR→翻译 组合 + 计时
    overlay.py            # 透明、置顶、点击穿透的覆盖层（PySide6）
    worker.py             # 后台线程，定时跑 pipeline
    app.py                # 装配与主循环
  scripts/selftest.py     # 离线自测 OCR+翻译（无需 GUI）
```

## 安装

```bash
pip install -r requirements.txt
```

> **Windows 提示 "'python' 不是内部或外部命令"**：本项目依赖安装在 **PyCharm 的 Python 3.13**
> （`D:\PyCharm 2025.1.3.1\python.exe`），系统的 `python` 可能不在 PATH。请在 cmd 里用全路径，
> 或先设一个变量：
> ```bat
> set PY="D:\PyCharm 2025.1.3.1\python.exe"
> %PY% --version
> %PY% main.py --list-windows
> ```
> 注意：`py`（3.14）与 PyCharm 的 Python 3.13 不是同一环境，依赖只装在了 3.13 上。

## 使用（在 `glossdesk` 目录下运行）

```bash
# 1) 先列出可见窗口，找到目标软件标题关键词
python main.py --list-windows

# 2) 对目标窗口开启实时覆盖翻译（默认每 1500ms 刷新，翻译用 mymemory）
python main.py --window "Docker" --interval 1500

# 3) 离线链路验证（不联网、不需要目标窗口）：确认 OCR 与覆盖坐标是否正常
python main.py --window "Docker" --duration 30 --translator echo

# 4) 运行固定时长后自动退出并打印延迟统计
python main.py --window "Docker" --duration 20
```

参数：`--interval` 刷新间隔(ms)、`--translator` 翻译后端、`--min-conf` OCR 置信度阈值、
`--font-size` 覆盖字号、`--duration` 运行秒数后自动退出(0=常驻)。

> 退出：带 `--duration` 会自动退出；常驻模式在控制台按 `Ctrl+C` 结束。

## 图形界面（推荐，真正能用的形态）

```bat
set PY="D:\PyCharm 2025.1.3.1\python.exe"
%PY% main.py
```
打开主窗口后：① 在列表里选一个**含英文界面的目标窗口** → ② 调参数（翻译引擎/刷新间隔/字号/置信度）→
③ 点“开始实时翻译”，目标窗口文字位置会叠加中文；点“停止”结束。
> 覆盖层点击穿透，可继续操作原软件；请保持目标窗口可见（别被主窗口遮住）。

不带任何参数运行 `main.py` 即启动本界面；命令行直跑模式（`--window ...`）仍保留。

## 离线自测（无需 GUI）

```bash
python scripts/selftest.py echo        # 不联网，验证 OCR + 链路
python scripts/selftest.py mymemory    # 联网验证真实翻译（需可访问外网）
```

## 已知约束（原型阶段）

- **翻译后端**：默认 `mymemory` 为免费公共接口，国内网络可达性/限流不稳定；不可用时翻译会回退原文。
  离线请用 `--translator echo`。后续接华为云 **MaaS** 作为正式后端（`translate.py` 已预留 `_maas`）。
- **坐标系**：进程声明 DPI 感知 + Qt 强制 `QT_SCALE_FACTOR=1`，统一按物理像素对齐；极端缩放/多屏下仍可能偏几像素。
- **适用范围**：优先支持**半静态界面**（设置页/菜单/表单/弹窗）；视频、游戏、高频滚动等动态界面体验会差。
- **隐私**：OCR 在**本地**完成，默认只把**识别出的文本**送翻译，不上传屏幕图像。

## 性能优化：增量 OCR

默认开启增量识别（`config.enable_incremental=True`）：每帧做帧差检测，只对**变化区域**重新 OCR，
未变化区域复用上一帧结果，配合译文缓存；窗口尺寸变化或首帧自动全量。实测整窗首帧约数秒，
静止/小变化后续帧可降到数百毫秒级（见 `scripts/bench_pipeline.py`）。
可用 `Config.diff_threshold / min_roi_area` 调整灵敏度。

## 选择性翻译与字号匹配

- **只翻该翻的**：`glossdesk/textfilter.py` 会跳过——已含中文的文本、文件路径/URL、代码/标识符
  （snake_case / camelCase / SCREAM / PascalCase、含数字）、常见技术术语/品牌/缩写，以及
  `glossdesk/blocklist.txt` 里的屏蔽词；其余正常英文（菜单、句子）才翻译。
- **字号匹配**：覆盖层按每个 OCR 文本块的高度设定字号（= 识别到的原文大小），不再各自缩放，视觉与原 UI 一致。
- **样式可定制**：背景色自动采样自原文周围；`blocklist.txt` 可增删屏蔽词。

## 两种显示模式（按场景选）

- **译文对照面板（推荐用于 Claude / ChatGPT 等聊天与长文本）**：右侧面板列出「原文 → 译文」，
  不覆盖原窗口、不跳动、无需像素对齐，对长段落友好。
- **原位覆盖（适合菜单 / 按钮 / 设置 / 弹窗等短文本）**：中文直接盖在原位置；超长段落块自动跳过（交给对照模式）。

稳定性要点：画面变化时**整帧原子替换**（不再新旧混排）、滚动时**节流防抖**、字号**分档统一**、
单帧**限块/限译 + 超时**，并写 `glossdesk_crash.log` 崩溃日志。
性能说明：纯 CPU 的 OCR 在整窗/长文本首帧及每次变化时较慢（数秒），画面不变时复用不重算；
正式提速与翻译质量请接**华为云 MaaS**（批量、质量高），mymemory 免费但慢且质量一般。

## 华为云 MaaS 接入与自检

三种翻译引擎：mymemory（免费，慢/一般）、echo（占位）、**maas（华为云，推荐：批量、快、质量高）**。

- **桌面端（推荐）**：主界面「3. 华为云 MaaS 配置」填 Endpoint / API Key / 模型名 → 点「保存配置到本地」
  （写入 `maas_config.json`，已在 `.gitignore`）→ 翻译引擎选 maas。
- **或用环境变量**（Web / 部署同样）：`GLOSSDESK_MAAS_ENDPOINT` / `GLOSSDESK_MAAS_API_KEY` / `GLOSSDESK_MAAS_MODEL`。
- **自检**：
  - 离线自测（无需真实凭据，用本地 mock）：`python scripts/test_maas.py --mock`
  - 真实连通性：`python scripts/test_maas.py --endpoint https://<host>/v1 --key <KEY> --model <MODEL>`

MaaS 走 OpenAI 兼容 `/chat/completions`，一次请求批量翻译整屏文本。

## 下一步（验证通过后）

1. 接入华为云 **MaaS** 翻译 + **Redis** 译文缓存 + **RDS** 术语库；
2. 云端翻译服务封装为 API，部署 **ECS/CCE**，配 **Flask+ECharts** 可视化 Demo 页；
3. 走通 CodeArts（需求→代码→构建→修复→部署）与 Skills 开通 RDS/Redis；
4. 打包开源材料（源码/部署/文档/LICENSE/演示视频）。

## 稳定性 / 存储 / 打包（本版已实现）

- **稳定性加固**：①覆盖层只覆盖**目标窗口矩形**（不再全屏透明，规避多屏/混合DPI闪退）；
  ②绘制逐块异常隔离；③OCR/翻译在**后台线程内构建与运行**（避免 onnxruntime 跨线程）；
  ④崩溃自动写入 `glossdesk_crash.log`（faulthandler + sys.excepthook），便于定位。
- **存储（可选，未配置自动降级）**：
  - 翻译历史 → 华为云 **RDS for MySQL**（`GLOSSDESK_RDS_HOST/PORT/USER/PASSWORD/DATABASE`），否则本地 `glossdesk_history.db`(SQLite)；
  - 译文缓存 → 华为云 **DCS for Redis**（`GLOSSDESK_REDIS_HOST/PORT/DB/PASSWORD`），否则进程内内存。
  - Web Demo 的 `/api/history` 可查看当前使用的存储/缓存模式与历史。
- **打包**：运行 `build_exe.bat` 生成 `dist\GlossDesk\GlossDesk.exe`（PyInstaller，含 RapidOCR 模型，体积较大）。
