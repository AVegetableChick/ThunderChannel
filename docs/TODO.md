# ThunderChannel 开发进度清单（TODO）

## 阶段总览

### Phase 0：项目初始化（已完成）
- [x] 初始化 Git 仓库
- [x] 建立基础项目目录结构
- [x] 创建依赖配置（`pyproject.toml`、`requirements.txt`、`requirements-dev.txt`）
- [x] 创建项目开发文档（`README.md`、`AGENTS.md`、`CHANGELOG.md`、`docs/TODO.md`）
- [x] 创建应用程序入口（`main.py`、`thunderchannel/app.py`、`thunderchannel/ui/main_window.py`）
- [x] 建立基础日志系统（`thunderchannel/core/logger.py`）
- [x] 建立配置管理系统（`thunderchannel/core/config/`、`configs/defaults.yaml`）

### Phase 1：GUI 应用框架（待开始）
- [ ] 多页面主框架与左侧功能导航栏
- [ ] 运行总览页面
- [ ] 模拟器连接页面
- [ ] 副本挂机配置页面
- [ ] 广告奖励管理页面
- [ ] 素材管理页面框架
- [ ] 全局设置页面
- [ ] 底部实时日志面板与开始/暂停/停止控制栏
- [ ] MockDevice 与模拟数据演示模式

### Phase 2：ADB 与截图系统（待开始）
- [ ] `DeviceClient` 接口与 `ADBClient` 实现（`exec-out screencap -p` 等）
- [ ] 自动探测本地 ADB（含 MuMu Player 12 等常见模拟器）与设备枚举
- [ ] 手动 IP:Port 连接、断开、分辨率获取
- [ ] 内存截图读取与 UI 实时截图预览
- [ ] 点击 / 滑动测试与断线异常检测

### Phase 3：视觉识别与素材工具（待开始）
- [ ] OpenCV 模板匹配与多分辨率坐标映射
- [ ] ROI 区域支持与模板配置注册表
- [ ] GUI 截图裁剪、标定与即时匹配测试
- [ ] 基础游戏页面状态识别器

### Phase 4：任务引擎（待开始）
- [ ] 有限状态机与 `BaseTask` 生命周期
- [ ] 通用动作接口与超时/重试保护
- [ ] `QThread` Worker 调度与安全取消
- [ ] Dry Run 模式与异常截图保存

### Phase 5：副本挂机（待开始）
- [ ] 半自动副本挂机状态机（准备→战斗→结算→循环）
- [ ] 原地挂机 / 往复移动策略
- [ ] 体力不足与停止条件判断、战斗统计（不重复计数）

### Phase 6：奖励任务系统（待开始）
- [ ] 数据驱动广告奖励任务注册与导航
- [ ] 人工确认观看流程与结果校验

### Phase 7：发布准备（待开始）
- [ ] 完整测试与实机验证
- [ ] PyInstaller (`onedir`) 打包与发行包启动验证

---

## 当前已知缺失（需后续实机素材）
- 尚未提供《雷霆战机》真实游戏截图（主界面、副本准备、战斗中、胜利/失败结算、体力不足弹窗、广告入口等）。
- 尚未确定实际运行的模拟器分辨率与黑边情况（暂以 `720×1280` 作为默认参考分辨率）。
