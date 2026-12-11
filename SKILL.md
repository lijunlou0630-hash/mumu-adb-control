---
name: mumu-adb-control
description: 安卓模拟器（MuMu）全自动控制工具包 — 通过自带 ADB + Python uiautomator2 直接读安卓 UI 树、按文字/坐标点击、截图颜色分析。实战逆向「不背单词」App 的新学与复习算法（972步/11组完整跑通，颜色反推正确率100%）。适用于：操作模拟器内的任何安卓 App、UI 走查、流程自动化、界面分类与行为日志分析。
---

# MuMu 模拟器 ADB 控制工具包

让 Agent 直接控制安卓模拟器里的 App：读 UI 树、按文字/坐标点击、截图颜色分析、全流程自动化。控制模式经过真机验证。

## 1. 为什么不用 desktop-control（重要）

`desktop-control` 连接器读的是 **Windows UI Automation 树**。模拟器的安卓画布对它是一个**不透明黑盒**：能看到窗口但无子元素、点击穿透不到安卓层。**任何模拟器内 App 的自动化都必须走 ADB 通道**。

## 2. 环境与连接

| 项 | 值 |
|---|---|
| 模拟器 | MuMu 12（网易），Android 15 / SDK 35 / x86_64 |
| ADB 路径 | `<MUMU_INSTALL_DIR>\nx_main\adb.exe` |
| 连接地址 | `127.0.0.1:7555`（备选 `16384`） |
| Python 依赖 | `pip install -r requirements.txt` |

```bash
# 连接验证
"<MUMU_INSTALL_DIR>\nx_main\adb.exe" connect 127.0.0.1:7555
"<MUMU_INSTALL_DIR>\nx_main\adb.exe" devices
```

其他模拟器 ADB 端口参考：MuMu 7555、雷电 5555、夜神 62001、BlueStacks 5555（需在设置开 ADB 调试）。应用宝电脑版（腾讯 Androws）**封闭无 ADB，不可用**。

## 3. 核心控制模式

### 3.1 读 UI 树（比 OCR 可靠）

```python
import uiautomator2 as u2, re
d = u2.connect('127.0.0.1:7555')
xml = d.dump_hierarchy()
for m in re.finditer(r'<node[^>]*/>', xml):
    t = re.search(r'text="([^"]*)"', m.group(0))
    r = re.search(r'resource-id="([^"]+)"', m.group(0))
    b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', m.group(0))
```

### 3.2 点击——必须用坐标，不要用 `d(text=).click()`

实测教训：App 自定义按钮 `clickable="false"` 时 `d(text=).click()` 会**静默失败**。唯一可靠方式：

```python
def tap_text(d, text):
    xml = d.dump_hierarchy()
    for m in re.finditer(r'<node[^>]*/>', xml):
        tag = m.group(0)
        if f'text="{text}"' in tag:
            b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
            if b:
                x1,y1,x2,y2 = map(int, b.groups())
                d.click((x1+x2)//2, (y1+y2)//2)
                time.sleep(0.5)
                return True
    return False
```

### 3.3 截图（与 DOM 同坐标系）

```python
d.screenshot().save('shot.png')   # 返回 PIL Image
```

坐标系统一：`dump_hierarchy()` 的 bounds 与 `d.screenshot()` 像素一一对应，无需换算。

### 3.4 颜色分析反推正确答案

```python
from PIL import Image
def row_color(img, x1, y1, x2, y2):
    crop = img.crop((x1, y1, x2, y2)).getdata()
    greens = reds = total = 0
    for R, G, B in crop:
        total += 1
        if G > R+20 and G >= B and R < 190: greens += 1
        elif R > G+40 and R > B+40: reds += 1
    return greens/total*100, reds/total*100
```

判据：正确项青绿 RGB≈(152,198,188) 绿占比 >20%；错误项红 (225,157,156)。点选项后 sleep 0.65 等动画稳定再采样。

## 4. 稳定性铁律

1. **所有按钮用坐标点击**，绝不依赖 clickable 属性。
2. **点击过快会误触弹窗**：连点单词区会弹出释义卡片遮挡界面。每次 tap 后 sleep(0.3~0.5)，检测到弹窗点右上空白 `(2100,300)` 关闭。
3. **界面文案用子串匹配**（如 `"单词辨识完成" in joined`），不能用列表成员判断（文案有「首组/本组」变体）。
4. **UI 层只能看行为与展示结果**；精确算法参数（服务端调度权重、SM-2 系数）需抓包（mitmproxy）才能触达。

## 5. 自带脚本（位于项目 scripts/ 目录）

| 脚本 | 用途 |
|------|------|
| `bbdc_v3.py` | 学习流程全自动：`python scripts/bbdc_v3.py full --maxgroups 11` |
| `bbdc_v3_unknown.py` | 对照实验版（自评点「不认识」），验证分支调度 |
| `review_interval.py` | 复习间隔单变量对照实验 |
| `review_explore.py` | 复习流程探索器 |
| `scripts/analyze_flow.py` | 日志 → 流程统计分析 |

配置用环境变量：`MUMU_ADB_ADDR` / `BBDC_PKG` / `MUMU_ADB_OUT_DIR`（详见 README）。

## 6. 典型工作流

1. `dump_hierarchy` 摸清界面结构，建 resource-id 字典
2. 枚举所有按钮，逐个点击观察反馈 → 建「按钮→结果」映射表
3. 用颜色分析/词典反推正确答案，建立答案库实现自动答对
4. 单变量对照实验（如目标词点「忘记」其余全点「认识」）分离调度效果
5. 从小结/结算界面抓调度结果（如间隔文案）
6. 全流程批量跑 + JSONL 逐步日志 → 统计分析 → 工程规格文档
