# Changelog

## [Unreleased] - Milestone 3

### Added
- 实现自动化状态机核心引擎（`thunderchannel/core/engine/`）：
  - `context.py`：统一任务生命周期状态 `TaskStatus`、线程安全暂停/停止同步机制 `ExecutionContext`，以及自动异常现场留存（保存截图 `screenshot.png` 与 `context.json` 至 `%LOCALAPPDATA%/ThunderChannel/error_captures/` 并限制保留数量）。
  - `actions.py`：`AutomationActions` 通用安全动作封装（截图复用广播、页面识别、模板查找/等待/点击、滑动、返回键、可中断睡眠），原生支持 **Dry Run 空跑演练** 模式与停止后零残留触控保护。
  - `state_machine.py`：支持单状态超时保护的确定性有限状态机 `StateMachine`。
- 实现《雷霆战机》指定副本持续挂机模块（`thunderchannel/tasks/`）：
  - `base_task.py`：统一任务基类 `BaseTask` 与结果结构 `TaskResult`。
  - `dungeon/strategies.py`：实现 `IdleStrategy`（原地挂机）、`PatrolStrategy`（左右往复移动，自动避开左下角炸弹图标区域）与 `CustomStrategy` 扩展接口。
  - `dungeon/task.py`：实现完整 `DungeonTask` 有限状态机，支持主界面/选关星图/准备弹窗/战斗中多起点接管、**星图双向重叠滑动寻关与画面静止撞底掉头检测**、`common.stamina_purchase` 体力不足安全停机、阵亡复活弹窗自动点击右上角关闭防扣钻石、单局严格单次胜负统计、连败上限/次数上限/时长上限/单局超时/未知界面超时多重安全停机。
- 实现后台任务调度服务（`thunderchannel/services/task_service.py`）并与 `DeviceService` 协同：任务执行期间自动挂起预览定时器并将每次任务截图实时推送至右侧预览面板，设备断线时自动触发安全停机。
- 新增 GUI 页面与全局任务控制栏（`thunderchannel/ui/`）：
  - **运行总览页面**（`pages/dashboard_page.py`）：实时展示设备、任务状态、识别到的游戏页面、累计时长、胜负场次与胜率、异常现场入口（未启用 OCR 的体力项如实显示为「未知」）。
  - **副本挂机页面**（`pages/dungeon_page.py`）：可视化配置目标关卡模板下拉选择、星图寻关方向与步数、运行模式、挑战次数/时长/连败/超时阈值、战斗策略与 Dry Run 开关。
  - **主窗口底部全局控制栏**（`main_window.py`）：支持全局一键「开始挂机」、「暂停/继续」与「紧急停止」。
- 更新 `configs/screens.yaml` 接入 `common.stamina_purchase` 体力购买弹窗最高优先级识别规则。
- 新增端到端状态机集成测试 `tests/integration/test_dungeon_task_flow.py`，覆盖星图滑动寻关、多局胜利防重复统计、体力不足停机、阵亡叉掉复活与连败停机、未知界面超时现场留存及 Dry Run / 手动停止。

### Fixed
- 修复星图滑动寻关的手指滑动方向与寻找高/低编号关卡方向相反的问题（向下找旧关对应手指上滑，向上找新关对应手指下滑）。

## [Unreleased] - Milestone 2

### Added
- 实现计算机视觉识别核心（`thunderchannel/core/vision/`）：
  - `image_io.py`：基于 `np.fromfile` / `cv2.imdecode` 与原子写入的图像读写辅助函数，完整支持 Windows 中文路径。
  - `resolution.py`：归一化 ROI 像素转换、跨分辨率等比缩放、屏幕方向与宽高比兼容性检测、纯黑边（Letterbox）有效视口识别；在方向或宽高比不兼容时拒绝输出点击坐标（`UnreliableResolutionError` / `tap_point=None`）。
  - `matcher.py`：线程安全的 `TemplateMatcher`，支持 `TM_CCOEFF_NORMED` / `TM_CCORR_NORMED` / `TM_SQDIFF_NORMED`、灰度匹配、多尺度搜索、跨分辨率模板缩放与 LRU 缓存。
  - `template_registry.py`：`TemplateRegistry` 支持内置只读模板与 `%LOCALAPPDATA%/ThunderChannel/templates/` 用户模板分层合并、增删改查以及 `.zip` 素材包导入导出（含路径越界校验）。
  - `screen_detector.py`：支持优先级排序、`all_of` / `any_of` / `none_of` 多模板组合、单帧结果缓存的通用 `ScreenDetector`，以及连续帧防抖确认器 `ConsecutiveScreenTracker`。
- 新增游戏页面状态定义与配置（`thunderchannel/game/screens.py`、`configs/screens.yaml`、`configs/templates.yaml`）：新增 `REVIVE_PROMPT`（阵亡复活弹窗）状态，并基于实机标定的 9 个真实模板配置完整页面优先级识别规则（未采集模板自动安全跳过并回退 `UNKNOWN`）。
- 实现 **素材管理** 图形工作台（`thunderchannel/ui/widgets/template_canvas.py`、`thunderchannel/ui/pages/template_page.py`）：
  - 支持从已连接设备抓取画面、从右侧实时预览面板一键「送至裁剪」或加载本地图片。
  - 支持在画布上鼠标拖拽框选模板裁剪区域或 ROI 搜索区域，编辑模板元数据并保存/删除模板，导入/导出 `.zip` 素材包。
  - 支持单模板即时匹配测试与整页识别测试，可视化绘制 ROI 虚线框、匹配框、置信度标签与推荐点击准星。
- 增强 `MockDevice` 诊断画面：绘制明确标记 `MOCK` 的等比缩放静态测试按钮，便于在无真机环境下验证完整裁剪与跨分辨率匹配流程。
- 优化 `ADBClient` 设备扫描发现（`auto_connect_local`）：点击「扫描设备」时自动读取本地 MuMu Player 12 / BlueStacks 实例端口配置并探测本机活跃模拟器 TCP 端口自动执行 `adb connect`，解决先启动程序/ADB 后启动 MuMu 12 时 `adb devices` 不自动显示 `127.0.0.1:16384` 等端口的问题。
- 新增素材采集规范文档 `docs/TEMPLATE_GUIDE.md` 以及单元测试 `test_vision_resolution.py`、`test_vision_matcher.py`、`test_registry_and_screen_detector.py`、`test_template_page.py`。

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
