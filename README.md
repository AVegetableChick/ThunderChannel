# ThunderChannel（雷霆助手）

面向《雷霆战机》手游（安卓模拟器）的 Windows 桌面端自动化辅助工具，采用 `Python 3.11 + PySide6 + ADB + OpenCV + 有限状态机` 架构开发。

> 当前已完成 **Milestone 1（精简主框架 + 模拟器连接与画面预览）** 的核心实现与单元测试/Mock 演示验证，真机 ADB 联调待开启模拟器后验证；视觉识别与素材采集（Milestone 2）、副本挂机（Milestone 3）及广告奖励（Milestone 4）将在后续闭环阶段实现。

---

## 环境要求

- Windows 10 / Windows 11
- Python 3.11（推荐独立 Conda 环境 `thunderchannel`）
- 安卓模拟器（如 MuMu Player 12 / 雷电 / 夜神 / BlueStacks，需开启 ADB 调试；无模拟器时可使用内置 Mock 演示模式）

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
├── main.py                         # 桌面应用入口
├── pyproject.toml                  # 工程配置与 pytest 设置
├── requirements.txt                # 运行时锁定依赖
├── requirements-dev.txt            # 开发与打包依赖
├── configs/
│   └── defaults.yaml               # 默认配置模板
├── thunderchannel/
│   ├── app.py                      # 应用启动引导与生命周期
│   ├── core/
│   │   ├── paths.py                # 用户可写目录与打包资源路径解析
│   │   ├── logger.py               # 分级轮转日志系统
│   │   ├── config/                 # Pydantic 配置模型与原子持久化管理
│   │   └── device/                 # DeviceClient 接口、ADBClient（含 ADB 探测）与 MockDevice
│   ├── services/
│   │   ├── device_service.py       # 基于 QThread 的异步设备管理与预览轮询服务
│   │   └── log_service.py          # Python logging 到 Qt UI 的线程安全桥接
│   └── ui/
│       ├── main_window.py          # 主窗口（导航栏、页面区、预览区、底部日志）
│       ├── themes.py               # 深色 / 浅色 QSS 主题样式
│       ├── pages/                  # 模拟器连接、运行日志、全局设置页面
│       └── widgets/                # 实时截图预览面板与底部日志面板
├── tests/unit/                     # 单元测试
├── scripts/run.bat                 # Windows 快捷启动脚本
└── docs/TODO.md                    # 分阶段开发进度跟踪
```

用户配置文件与运行日志默认存储在 `%LOCALAPPDATA%\ThunderChannel\`（可通过环境变量 `THUNDERCHANNEL_DATA_DIR` 覆盖，便于测试隔离）。
