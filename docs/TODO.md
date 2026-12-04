# ThunderChannel 开发进度清单（TODO）

> 本项目采用**按功能纵向闭环**的推进方式（对应 `STARTUP.md` 各阶段能力，但优先打通真实可用链路，不提前堆砌无底层支撑的空页面）。

## 已完成 / 进行中

### Milestone 0：工程初始化（对应 STARTUP Phase 0，已完成）
- [x] 初始化 Git 仓库与远程仓库同步
- [x] 建立基础项目目录结构
- [x] 创建依赖配置（`pyproject.toml`、`requirements.txt`、`requirements-dev.txt`）
- [x] 创建项目开发文档（`README.md`、`AGENTS.md`、`CHANGELOG.md`、`docs/TODO.md`）
- [x] 创建应用程序入口（`main.py`、`thunderchannel/app.py`、`thunderchannel/ui/main_window.py`）
- [x] 建立基础日志系统（`thunderchannel/core/logger.py`）
- [x] 建立配置管理系统（`thunderchannel/core/config/`、`configs/defaults.yaml`）

### Milestone 1：精简主框架 + 模拟器连接与画面预览（已完成，真机联调通过）
> 目标：先让程序真正连上模拟器、看到实时画面、测通点击与滑动，不提前放置业务空页面。
- [x] **设备通信层（`thunderchannel/core/device/`）**
  - [x] 统一 `DeviceClient` 接口（枚举、连接/断开、分辨率、截图、点击、滑动、按键）
  - [x] `ADBClient` 实现（绑定序列号、超时控制、内存读取 `exec-out screencap -p`、不强杀第三方 ADB 服务）
  - [x] 自动探测本地 ADB 与活跃模拟器端口挂载（兼容 MuMu Player 12 / 雷电 / 夜神 / BlueStacks）
  - [x] `MockDevice` 演示实现（无真机环境下模拟分辨率、截图画面与输入响应）
- [x] **应用服务层（`thunderchannel/services/`）**
  - [x] `DeviceService` 异步管理设备扫描、连接、定时截图拉取（`QThread`/Worker，不阻塞 UI 主线程）
  - [x] `QtLogBridge` 线程安全实时日志桥接
- [x] **精简 GUI 框架与页面**
  - [x] 主窗口布局：顶部连接状态、左侧导航栏、中央功能区、右侧模拟器实时预览、底部实时日志面板
  - [x] **模拟器连接页面**、**运行日志页面**、**全局设置页面**
- [x] **实机联调验证（已通过）**：本地 MuMu Player 12（`127.0.0.1:16384`）真机自动探测扫描、连接、实时截图预览与点击控制验证通过。

### Milestone 2：视觉识别与素材采集工具（已完成，真机测试与核心模板标定通过）
> 目标：提供完整的多分辨率模板识别体系与 GUI 素材裁剪/标定/测试工作台。
- [x] **图像识别引擎（`thunderchannel/core/vision/`）**
  - [x] OpenCV 模板匹配（支持 `TM_CCOEFF_NORMED` / `TM_CCORR_NORMED` / `TM_SQDIFF_NORMED`、灰度匹配、置信度与耗时统计、多尺度与模板缓存、Windows 中文路径安全读写）
  - [x] 归一化 ROI 区域与多分辨率坐标映射（默认参考 `720×1280`，支持屏幕方向/宽高比兼容性校验与黑边视口识别，不兼容时拒绝不可靠点击）
  - [x] 模板配置注册表（内置只读 `configs/templates.yaml` 与用户可写 `%LOCALAPPDATA%/ThunderChannel/templates/` 合并管理，支持 `.zip` 素材包安全导入/导出）
  - [x] 基础页面状态识别器（`ScreenDetector` 优先级排序 + `all_of` / `any_of` / `none_of` 多模板联合判断 + 单帧缓存 + `ConsecutiveScreenTracker` 连续帧确认）
- [x] **素材管理页面（`thunderchannel/ui/pages/template_page.py`）**
- [x] **真机裁剪与识别验证（已通过）**：已完成主界面闯关入口、普通星图锚点、第53关节点、准备弹窗出击、体力购买弹窗、战斗中核弹锚点、阵亡复活弹窗与关闭、失败弹孔锚点与结算继续共 10 个真实模板标定，并在 `configs/screens.yaml` 配置验证通过。

### Milestone 3：自动化引擎 + 副本持续挂机（已完成，真机连续挂机验证通过）
> 目标：构建受安全保护机制约束的状态机引擎，并交付第一个完整游戏业务功能。
- [x] **自动化执行引擎（`thunderchannel/core/engine/`）**
  - [x] 有限状态机 `StateMachine`、`BaseTask` 统一生命周期与通用安全动作 `AutomationActions`（暂停、取消、单状态超时、重复操作保护）
  - [x] `TaskService` 串行后台任务调度与 `DeviceService` 截图复用协同（挂机期间自动挂起预览定时器并实时推送任务截图，禁止跨线程改 UI）
  - [x] Dry Run 空跑演练模式（只截图识别与输出决策日志，不发送真实点击/滑动）
  - [x] 异常自动保存现场（保存截图 `screenshot.png` 与状态/动作/匹配上下文 `context.json` 至 `error_captures/`，自动保留最近 30 份）
- [x] **副本挂机与运行总览（`thunderchannel/tasks/dungeon/`、`thunderchannel/ui/`）**
  - [x] 副本挂机状态机 `DungeonTask`（支持从主界面/选关星图/准备弹窗/战斗中接管；支持**星图双向重叠滑动寻关与撞底自动掉头**）
  - [x] 战斗策略（`IdleStrategy` 原地挂机、`PatrolStrategy` 左右规律巡航移动、`CustomStrategy` 扩展接口）
  - [x] `common.stamina_purchase` 体力不足检测安全停机、阵亡复活弹窗自动叉掉防花钻石、连败/超时/未知界面安全停机、单局防重复统计
  - [x] 新增 **运行总览页面**（`dashboard_page.py`）、**副本挂机页面**（`dungeon_page.py`）与主窗口底部全局 **开始挂机 / 暂停·继续 / 紧急停止** 控制栏
- [x] **实机连续挂机验证（已通过）**：在 MuMu Player 12 上实机验证通过，Dry Run 空跑演练、「刷至体力不足」与「指定挑战次数」两种运行模式均正常运行。

---

## 规划路线（下一阶段）

### Milestone 4：广告奖励管理 + 打包发布（对应 Phase 6 + Phase 7）
> 目标：接入数据驱动的激励广告管理（人工确认观看）并完成 Windows 桌面发行包构建。
- [ ] **广告奖励管理**
  - [ ] 数据驱动奖励任务注册、导航与剩余次数检测
  - [ ] 人工确认观看广告流程与异常暂停接管（严禁伪造观看或跳过验证）
  - [ ] 新增 **广告奖励页面**
- [ ] **测试与打包发布**
  - [ ] 真机环境下完整稳定性验证
  - [ ] `PyInstaller` (`onedir`) 打包脚本（`packaging/ThunderChannel.spec`、`scripts/build.bat`）与独立 EXE 启动验证
