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

### Milestone 1：精简主框架 + 模拟器连接与画面预览（代码与单元测试已完成，待真机联调）
> 目标：先让程序真正连上模拟器、看到实时画面、测通点击与滑动，不提前放置业务空页面。
- [x] **设备通信层（`thunderchannel/core/device/`）**
  - [x] 统一 `DeviceClient` 接口（枚举、连接/断开、分辨率、截图、点击、滑动、按键）
  - [x] `ADBClient` 实现（绑定序列号、超时控制、内存读取 `exec-out screencap -p`、不强杀第三方 ADB 服务）
  - [x] 自动探测本地 ADB（兼容 MuMu Player 12 / 雷电 / 夜神 / BlueStacks，不硬编码端口）
  - [x] `MockDevice` 演示实现（无真机环境下模拟分辨率、截图画面与输入响应）
- [x] **应用服务层（`thunderchannel/services/`）**
  - [x] `DeviceService` 异步管理设备扫描、连接、定时截图拉取（`QThread`/Worker，不阻塞 UI 主线程）
  - [x] `QtLogBridge` 线程安全实时日志桥接
- [x] **精简 GUI 框架与页面**
  - [x] 主窗口布局：顶部连接状态、左侧导航栏、中央功能区、右侧模拟器实时预览、底部实时日志面板
  - [x] **模拟器连接页面**：自动扫描/手动 `IP:Port`/ADB 路径配置、连接/断开、分辨率显示、手动刷新截图、点击/滑动测试、Mock 模式切换
  - [x] **运行日志页面**：Python `logging` 实时接入 UI、日志等级过滤、清空与导出
  - [x] **全局设置页面**：主题（深/浅色）、日志等级、截图间隔、参考分辨率、配置导入/导出与恢复默认
- [ ] **实机联调验证（未验证）**：启动本地 MuMu Player 12，验证真机扫描/连接、实时截图预览与点击/滑动控制。

---

## 规划路线（按功能闭环逐步交付）

### Milestone 2：视觉识别与素材采集工具（对应 Phase 3）
> 目标：在已获取真机画面的基础上，直接通过 GUI 完成游戏素材裁剪、标定与识别验证。
- [ ] **图像识别引擎（`thunderchannel/core/vision/`）**
  - [ ] OpenCV 模板匹配（`TM_CCOEFF_NORMED` 等、置信度、耗时统计、模板缓存）
  - [ ] 归一化 ROI 区域与多分辨率坐标映射（默认参考 `720×1280`，检测方向/比例异常并拒绝不可靠点击）
  - [ ] 模板配置注册表（`configs/templates.yaml` 与用户自定义模板目录）
  - [ ] 基础页面状态识别器（多模板联合判断 + 页面优先级）
- [ ] **素材管理页面**
  - [ ] 从实时预览或本地截图加载画面、鼠标拖拽裁剪并保存模板
  - [ ] 设置模板命名、分类、阈值、ROI 与点击偏移
  - [ ] 即时测试匹配并可视化展示匹配框、置信度与推荐点击坐标

### Milestone 3：自动化引擎 + 副本持续挂机（对应 Phase 4 + Phase 5 + 总览页）
> 目标：构建受安全保护机制约束的状态机引擎，并交付第一个完整游戏业务功能。
- [ ] **自动化执行引擎（`thunderchannel/core/engine/`）**
  - [ ] 有限状态机、`BaseTask` 统一生命周期与通用动作接口（等待、重试、取消、结果验证）
  - [ ] `TaskService` 串行任务调度与 `QThread` Worker（安全停止、`STOPPING` 状态、禁止跨线程改 UI）
  - [ ] Dry Run 模式（只截图识别与决策，不发送真实点击/滑动）
  - [ ] 异常自动保存现场（截图、状态机状态、最近操作、模板匹配结果）
- [ ] **副本挂机与运行总览**
  - [ ] 副本挂机状态机（优先半自动：用户手动进入准备界面后接管循环挑战）
  - [ ] 战斗策略（`IdleStrategy` 原地挂机、`PatrolStrategy` 规律移动、`CustomStrategy` 接口）
  - [ ] 体力不足检测、连续失败/识别超时/未知界面安全停止、战斗不重复计数统计
  - [ ] 新增 **副本挂机页面** 与 **运行总览页面**（未识别数据明确显示“未知”，默认关闭自动买体力/复活）

### Milestone 4：广告奖励管理 + 打包发布（对应 Phase 6 + Phase 7）
> 目标：接入数据驱动的激励广告管理（人工确认观看）并完成 Windows 桌面发行包构建。
- [ ] **广告奖励管理**
  - [ ] 数据驱动奖励任务注册、导航与剩余次数检测
  - [ ] 人工确认观看广告流程与异常暂停接管（严禁伪造观看或跳过验证）
  - [ ] 新增 **广告奖励页面**
- [ ] **测试与打包发布**
  - [ ] 基于 `MockDevice` 与截图序列的端到端集成测试
  - [ ] 真机环境下完整稳定性验证
  - [ ] `PyInstaller` (`onedir`) 打包脚本（`packaging/ThunderChannel.spec`、`scripts/build.bat`）与独立 EXE 启动验证

---

## 当前已知缺失（需后续实机阶段采集）
- 尚未获取《雷霆战机》真实游戏截图（主界面、副本准备、战斗中、胜利/失败结算、体力不足弹窗、广告入口等）。
- 尚未采集真实运行中的模拟器窗口分辨率与潜在黑边情况（当前暂以 `720×1280` 作为默认参考分辨率）。
