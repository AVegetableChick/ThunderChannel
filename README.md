# ThunderChannel（雷霆助手）

面向《雷霆战机》手游（安卓模拟器）的 Windows 桌面端自动化辅助工具，采用 `Python 3.11 + PySide6 + ADB + OpenCV + 有限状态机` 架构开发。

> 当前处于 **Phase 0（项目初始化）**：已完成工程骨架、依赖锁定、配置持久化、日志系统与可启动 GUI 主窗口；模拟器通信、视觉识别、副本挂机与广告奖励模块将在后续阶段逐步实现。

---

## 环境要求

- Windows 10 / Windows 11
- Python 3.11（推荐独立 Conda 环境 `thunderchannel`）
- 安卓模拟器（如 MuMu Player 12 / 雷电 / 夜神 / BlueStacks，需开启 ADB 调试，后续 Phase 2 接入）

### 安装依赖

```powershell
conda create -n thunderchannel python=3.11 -y
conda activate thunderchannel
pip install -r requirements-dev.txt
```

### 启动应用

```powershell
conda activate thunderchannel
python main.py
```

或使用 `--smoke-test` 参数进行无阻塞窗口启动自检：

```powershell
python main.py --smoke-test
```

### 运行测试

```powershell
conda activate thunderchannel
pytest
```

---

## 目录说明

```text
ThunderChannel/
├── main.py                     # 桌面应用入口
├── pyproject.toml              # 工程配置与 pytest 设置
├── requirements.txt            # 运行时锁定依赖
├── requirements-dev.txt        # 开发与打包依赖
├── configs/
│   └── defaults.yaml           # 默认配置模板
├── thunderchannel/
│   ├── app.py                  # 应用启动引导与生命周期
│   ├── core/
│   │   ├── paths.py            # 用户可写目录与打包资源路径解析
│   │   ├── logger.py           # 分级轮转日志系统
│   │   └── config/             # Pydantic 配置模型与原子持久化管理
│   └── ui/
│       └── main_window.py      # Phase 0 主窗口
├── tests/unit/                 # 单元测试
├── scripts/run.bat             # Windows 快捷启动脚本
└── docs/TODO.md                # 分阶段开发进度跟踪
```

用户配置文件与运行日志默认存储在 `%LOCALAPPDATA%\ThunderChannel\`（可通过环境变量 `THUNDERCHANNEL_DATA_DIR` 覆盖，便于测试隔离）。
