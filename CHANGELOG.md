# Changelog

## [Unreleased] - Milestone 1

### Added
- 实现统一设备通信抽象与实现（`thunderchannel/core/device/`）：
  - `DeviceClient` 抽象接口、`DeviceInfo`、`DeviceError` / `DeviceConnectionError`。
  - `ADBClient`：支持本机常见模拟器 ADB 路径自动探测（含 MuMu Player 12 / 雷电 / 夜神 / BlueStacks）、序列号绑定、`adb devices -l` 与 `wm size` 解析、内存读取 `exec-out screencap -p` 截图、点击/滑动/按键命令封装及参数/超时校验。
  - `MockDevice`：内存级模拟设备，支持动态诊断画面、分辨率模拟与点击/滑动可视化反馈。
- 实现应用服务层（`thunderchannel/services/`）：
  - `DeviceService`：基于单 `QThread` Worker 串行调度设备扫描、连接、异步截图轮询与输入测试，防止阻塞 UI 主线程或争抢 ADB，支持断线检测与安全关闭。
  - `QtLogBridge`：线程安全地将 Python `logging` 日志实时推送至界面。
- 重构精简主窗口与功能页面（`thunderchannel/ui/`）：
  - 拆分主题样式（`themes.py`）、右侧实时画面预览面板（`widgets/preview_panel.py`，支持等比缩放、鼠标设备坐标映射、自动刷新、保存截图与安全点击开关）和底部日志面板（`widgets/log_panel.py`）。
  - 实现**模拟器连接**（`pages/device_page.py`）、**运行日志**（`pages/log_page.py`）与**全局设置**（`pages/settings_page.py`）页面。
- 新增配置项 `device.manual_endpoint` 以持久化手动输入的 `IP:端口`。
- 新增 `test_mock_device.py`、`test_adb_client.py`、`test_device_service.py` 并扩展 `test_app_startup.py` 测试覆盖。

### Changed
- 调整 `docs/TODO.md` 开发路线：由横向先搭齐全部空壳页面调整为按功能纵向闭环推进（Milestone 1 优先打通精简主框架 + ADB/Mock 连接与实时截图预览，随后依次推进素材匹配、副本挂机、广告奖励与打包发布）。

## [Unreleased] - Phase 0 / Milestone 0

### Added
- 初始化 Git 仓库与 `.gitignore`。
- 创建工程目录结构与依赖锁定配置（`pyproject.toml`、`requirements.txt`、`requirements-dev.txt`）。
- 实现用户数据目录解析（`thunderchannel/core/paths.py`，支持 Windows `%LOCALAPPDATA%/ThunderChannel` 与 `THUNDERCHANNEL_DATA_DIR` 测试隔离）。
- 实现基于 Python `logging` 的轮转日志系统（`thunderchannel/core/logger.py`）。
- 实现基于 `PyYAML + Pydantic` 的配置管理（`thunderchannel/core/config/`、`configs/defaults.yaml`），支持默认值补全、字段校验、损坏备份恢复、原子写入与导入导出。
- 实现 PySide6 主窗口与应用入口（`main.py`、`thunderchannel/app.py`、`thunderchannel/ui/main_window.py`），支持深浅色主题切换、窗口尺寸持久化与 `--smoke-test` 启动验证。
- 添加配置、日志与应用启动单元测试（`tests/unit/`）以及 `README.md`、`AGENTS.md`、`docs/TODO.md`。
