# 贡献指南 / Contributing

感谢参与 GlossDesk。

## 提交前请注意
- **不要提交** `maas_config.json`（含 API Key）、`dist/`、`build/`、`*.log`、`*.db`（已在 `.gitignore`）。
- 不要在任何源码/文档里硬编码 API Key，统一通过环境变量或界面配置。

## 流程
1. Fork 仓库，基于 `main` 新建分支。
2. 修改代码，保持与现有风格一致（PEP8，尽量单行 ≤ 120 字符）。
3. 自测：
   ```bat
   python -m compileall -q glossdesk webapp main.py scripts
   python scripts\test_maas.py --mock
   ```
4. 提交 Pull Request，说明改动目的与验证方式。

## 目录约定
- `glossdesk/` 桌面端核心包；`webapp/` Web 可视化 Demo；`scripts/` 自测与工具；`docs/` 截图与文档。
