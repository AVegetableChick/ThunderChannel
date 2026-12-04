# ThunderChannel（雷霆助手）

面向《雷霆战机》手游（安卓模拟器）的 Windows 桌面端自动化辅助工具，采用 `Python 3.11 + PySide6 + ADB + OpenCV + 有限状态机` 架构开发。

> 当前已完成 **Milestone 1（模拟器连接与画面预览）**、**Milestone 2（视觉识别引擎与素材采集工作台）** 与 **Milestone 3（有限状态机执行引擎 + 指定副本持续挂机 + 运行总览）** 的全部开发与真机联调验证（Dry Run、「刷至体力不足」及「指定挑战次数」模式均已实机通过）。激励广告任务管理与 EXE 打包将在 Milestone 4 完成。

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

或双击运行 `scripts\run.bat`。支持 `--smoke-test` 参数进行窗口启动自检：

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
├── assets/templates/               # 内置只读模板目录（common/dungeon/rewards）
├── configs/
│   ├── defaults.yaml               # 默认应用配置模板
│   ├── templates.yaml              # 内置只读模板清单
│   └── screens.yaml                # 游戏页面状态定义与优先级识别规则
├── thunderchannel/
│   ├── app.py                      # 应用启动引导与生命周期
│   ├── core/
│   │   ├── paths.py                # 用户可写目录与打包资源路径解析
│   │   ├── logger.py               # 分级轮转日志系统
│   │   ├── config/                 # Pydantic 配置模型与原子持久化管理
│   │   ├── device/                 # DeviceClient 接口、ADBClient 与 MockDevice
│   │   ├── vision/                 # 多分辨率/ROI 映射、OpenCV 模板匹配、注册表与页面识别器
│   │   └── engine/                 # 执行上下文、异常现场留存、通用安全动作与有限状态机
│   ├── game/
│   │   └── screens.py              # 《雷霆战机》页面状态 ID 与规则组装
│   ├── tasks/
│   │   ├── base_task.py            # 统一任务抽象接口与统计结构
│   │   └── dungeon/                # 指定副本持续挂机状态机、星图滑动寻关与战斗策略
│   ├── services/
│   │   ├── device_service.py       # 异步设备管理与预览轮询服务
│   │   ├── task_service.py         # 串行自动化任务调度与截图复用协同服务
│   │   └── log_service.py          # Python logging 到 Qt UI 的线程安全桥接
│   └── ui/
│       ├── main_window.py          # 主窗口（导航栏、页面区、预览区、日志区与全局启停控制栏）
│       ├── themes.py               # 深色 / 浅色 QSS 主题样式
│       ├── pages/                  # 运行总览、模拟器连接、副本挂机、素材管理、运行日志、全局设置
│       └── widgets/                # 实时预览面板、交互式裁剪/叠层画布与日志面板
├── tests/
│   ├── unit/                       # 单元测试与无头 GUI 测试
│   └── integration/                # 状态机端到端模拟流程集成测试
├── scripts/run.bat                 # Windows 快捷启动脚本
└── docs/
    ├── TEMPLATE_GUIDE.md           # 游戏截图裁剪标定规范与素材清单
    └── TODO.md                     # 分阶段开发进度跟踪
```

用户配置文件、运行日志、异常诊断现场与自定义裁剪模板默认存储在 `%LOCALAPPDATA%\ThunderChannel\`（可通过环境变量 `THUNDERCHANNEL_DATA_DIR` 覆盖，便于测试隔离）。
