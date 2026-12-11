# mumu-adb-control

> 用 ADB + uiautomator2 直接控制 MuMu 模拟器里的安卓 App：读 UI 树、按文字/坐标点击、截图颜色分析，全流程自动化。
>
> 从「不背单词」App 的算法逆向工程实战中提炼，所有控制模式经过真机验证。

## 为什么不用桌面自动化

桌面控制连接器（Windows UI Automation）读到的模拟器是一块**不透明画布**：看得见窗口，但读不到内部元素，点击也穿不透到安卓层。

**任何模拟器内 App 的自动化都必须走 ADB 通道**——本项目就是这条通道的实战工具箱。

## 功能范围

| 脚本 | 用途 | 关键能力 |
|---|---|---|
| `scripts/bbdc_v3.py` | 完整自动化学习器 | 11 种界面类型识别、颜色反推答案、答案库、全流程 JSONL 日志、跑完整组 |
| `scripts/bbdc_v3_unknown.py` | 对照实验版 | 第 3 遍自评改点「不认识」，验证分支调度差异 |
| `scripts/review_explore.py` | 复习流程探索器 | 覆盖自评卡/判定页/义项题/组完成等全部题型 |
| `scripts/review_interval.py` | 复习间隔单变量实验 | 对组内不同词施加不同档位，抓小结页间隔文案 |
| `scripts/analyze_flow.py` | 日志统计分析 | 题型/动作分布、颜色反推成功率、答错次数统计 |

核心机制：

- **UI 树直读**：`dump_hierarchy()` 解析 `text` / `resource-id` / `bounds`，比 OCR 可靠
- **坐标点击**：从 `bounds` 算中心点再点击，绕过 `clickable="false"` 时 `d(text=).click()` 静默失败的坑
- **颜色反推**：判定页截图采样行背景绿色/红色占比，反推出正确答案并建立答案库
- **全链路日志**：逐步 JSONL 记录 + 答案库 JSON，可供统计分析

## 环境要求

| 项 | 规格 |
|---|---|
| 模拟器 | MuMu 12（网易），Android 15 / SDK 35 / x86_64 |
| ADB | `<MUMU_INSTALL_DIR>\nx_main\adb.exe`（随 MuMu 安装） |
| 连接地址 | `127.0.0.1:7555`（备选 `16384`） |
| Python | 3.9+（实测 3.13） |
| 依赖 | `pip install -r requirements.txt` |

其他模拟器 ADB 端口：雷电 5555、夜神 62001、BlueStacks 5555（需在设置中开启 ADB 调试）。
应用宝电脑版（腾讯 Androws）**封闭无 ADB，不可用**。

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 连接 MuMu 模拟器
"<MUMU_INSTALL_DIR>\nx_main\adb.exe" connect 127.0.0.1:7555
"<MUMU_INSTALL_DIR>\nx_main\adb.exe" devices

# 3. 查看当前界面识别结果（不点击，只读）
python scripts/bbdc_v3.py status

# 4. 跑 30 步看看
python scripts/bbdc_v3.py run --n 30

# 5. 跑完整 11 组
python scripts/bbdc_v3.py full --maxgroups 11

# 6. 分析日志
python scripts/analyze_flow.py
```

## 配置

全部通过环境变量配置，无需改代码：

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MUMU_ADB_ADDR` | `127.0.0.1:7555` | 模拟器 ADB 地址 |
| `BBDC_PKG` | `cn.com.langeasy.LangEasyLexis` | 目标 App 包名 |
| `MUMU_ADB_OUT_DIR` | `<项目根>/runs` | 日志/答案库/截图输出目录 |

示例：

```bash
# 换端口 + 自定义输出目录
MUMU_ADB_ADDR=127.0.0.1:16384 MUMU_ADB_OUT_DIR=./my-runs python scripts/bbdc_v3.py status
```

Windows PowerShell：

```powershell
$env:MUMU_ADB_ADDR = "127.0.0.1:7555"
$env:MUMU_ADB_OUT_DIR = "D:\my-runs"
python scripts\bbdc_v3.py status
```

更完整的配置样例见 [`examples/config.example.json`](examples/config.example.json)。

## 稳定性铁律（实战踩坑总结）

1. **所有按钮用坐标点击**：App 自定义按钮 `clickable="false"` 时 `d(text=).click()` 会静默失败；必须从 UI 树 `bounds` 算中心点。
2. **点击后 sleep 0.3–0.5s**：过快连点会弹出释义卡片遮挡界面；检测到弹窗点右上空白 `(2100,300)` 关闭。
3. **文案用子串匹配**：如 `"单词辨识完成" in joined`，不要用列表成员判断（存在「首组/本组」变体）。
4. **颜色采样在动画稳定后**：点选项后 `sleep(0.65)` 再截图，DOM 展开后采样才准。
5. **UI 层只能看行为**：精确算法参数（服务端调度权重、SM-2 系数）需抓包才能触达。

## 作为 WorkBuddy Skill 使用

项目根目录的 `SKILL.md` 符合 WorkBuddy Skill 规范。安装到用户级 skills 目录即可被 Agent 自动发现：

```
C:\Users\<用户名>\.workbuddy\skills\mumu-adb-control\
```

安装后 Agent 会在需要操作模拟器 App 时自动加载本技能的控制模式与脚本用法。

## 项目结构

```
mumu-adb-control/
├── SKILL.md              WorkBuddy Skill 入口（控制模式 + 实战经验）
├── README.md             本文件
├── LICENSE               MIT 开源许可
├── requirements.txt      Python 依赖
├── .gitignore
├── CHANGELOG.md
├── scripts/              核心脚本（5 个）
├── tests/                纯逻辑单元测试（不依赖模拟器）
├── docs/                 深度文档（环境/算法/实验方法）
└── examples/             配置样例
```

## 测试

单元测试不依赖模拟器，可随时跑：

```bash
python -m unittest discover -s tests -v
```

## 免责声明

本项目仅用于个人学习、自动化测试和 UI 走查研究。请遵守目标 App 的服务条款与当地法律法规，勿用于刷量、作弊或任何商业牟利场景。作者不对使用本项目产生的任何后果负责。

## License

[MIT](LICENSE) © 2026 mumu-adb-control contributors
