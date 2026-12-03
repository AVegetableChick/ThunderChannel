# Changelog

## [Unreleased] - Phase 0

### Added
- 初始化 Git 仓库与 `.gitignore`。
- 创建工程目录结构与依赖锁定配置（`pyproject.toml`、`requirements.txt`、`requirements-dev.txt`）。
- 实现用户数据目录解析（`thunderchannel/core/paths.py`，支持 Windows `%LOCALAPPDATA%/ThunderChannel` 与 `THUNDERCHANNEL_DATA_DIR` 测试隔离）。
- 实现基于 Python `logging` 的轮转日志系统（`thunderchannel/core/logger.py`）。
- 实现基于 `PyYAML + Pydantic` 的配置管理（`thunderchannel/core/config/`、`configs/defaults.yaml`），支持默认值补全、字段校验、损坏备份恢复、原子写入与导入导出。
- 实现 PySide6 主窗口与应用入口（`main.py`、`thunderchannel/app.py`、`thunderchannel/ui/main_window.py`），支持深浅色主题切换、窗口尺寸持久化与 `--smoke-test` 启动验证。
- 添加配置、日志与应用启动单元测试（`tests/unit/`）以及 `README.md`、`AGENTS.md`、`docs/TODO.md`。
