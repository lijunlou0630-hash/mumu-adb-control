# 02 · 核心算法与控制模式

## 1. UI 树直读

`uiautomator2.dump_hierarchy()` 返回安卓视图层级的 XML，每个 `<node>` 带：

- `text` / `content-desc`：可见文案
- `resource-id`：控件标识（如 `tv_word`、`tv_selectItem`、`main_btn`）
- `bounds="[x1,y1][x2,y2]"`：屏幕坐标
- `clickable`：是否可点击（**不可信**，见下）

解析示例：

```python
import uiautomator2 as u2, re
d = u2.connect('127.0.0.1:7555')
xml = d.dump_hierarchy()
for m in re.finditer(r'<node[^>]*/>', xml):
    tag = m.group(0)
    t = re.search(r'text="([^"]*)"', tag)
    b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
    # 提取 text 与 bounds
```

## 2. 坐标点击（关键）

**坑**：App 自定义按钮往往 `clickable="false"`，此时 `d(text="认识").click()` 会**静默失败**——不报错、也不点击。

**解法**：从 UI 树拿 `bounds`，算中心点后 `d.click(x, y)`：

```python
def tap_text(d, text):
    for m in re.finditer(r'<node[^>]*/>', d.dump_hierarchy()):
        tag = m.group(0)
        if f'text="{text}"' in tag:
            b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
            if b:
                x1, y1, x2, y2 = map(int, b.groups())
                d.click((x1 + x2) // 2, (y1 + y2) // 2)
                time.sleep(0.5)
                return True
    return False
```

坐标系统一：`dump_hierarchy()` 的 bounds 与 `d.screenshot()` 的像素**一一对应**，无需换算。

## 3. 界面分类

`status()` 根据文案子串 + resource-id 组合判定界面类型：

| 类型 | 判据 |
|---|---|
| `POPUP` | `word_display` / `c_more_detail` / 「查看详细释义」 |
| `SPELL_QUIT` | 「确定放弃拼写测试吗」 |
| `GROUP_DONE` | 「单词辨识完成」 |
| `SUMMARY` | 「快速回顾本组单词」或（「今日已学」+「再学一组」）|
| `DIALOG` | 「仍然学习」/「马上复习」 |
| `MAIN` | 「Learn」+「Review」 |
| `SELF` | 「认识」+「不认识」 |
| `JUDGE` | 「继续」+ `tv_word_meaning` |
| `STUDY` / `STUDY2` | 例句/「下一词」 |
| `CHOICE` | `tv_selectItem` + 「看答案」 |

## 4. 颜色反推答案

判定页选项行背景色编码了正确性：

| 类别 | RGB 采样 | 判据 |
|---|---|---|
| 正确项 | (152, 198, 188) 青绿 | 绿占比 > 20% |
| 错误项 | (225, 157, 156) 红 | 红占比 > 20% |
| 干扰项 | (225, 219, 221) 灰 | 两者均 < 20% |

实现要点：

```python
def row_color(img, bounds):
    # 只采样每行中心水平带（y 中点 ±10），足量且快
    crop = img.crop((sx1, yc-10, sx2, yc+10))
    greens = reds = 0
    for R, G, B in crop.getdata():
        if G > R+20 and G >= B and R < 190: greens += 1
        elif R > G+40 and R > B+40: reds += 1
    return greens/total*100, reds/total*100
```

**时序坑**：点选项后有展开动画，必须 `time.sleep(0.65)` 等 DOM 稳定再截图，否则采到过渡色导致误判。

反推出正确答案后存入答案库 `bbdc_v3_answers.json`（键为规范化单词，值为中文释义），下次 CHOICE 阶段直接复用，形成自增强闭环。

## 5. 稳定性铁律

1. 坐标点击优先，不依赖 `clickable` 属性
2. 每次 tap 后 sleep 0.3–0.5s，防连点误触弹窗
3. 检测到释义弹窗点右上空白 `(2100,300)` 关闭
4. 文案子串匹配，不用列表成员判断（有「首组/本组」变体）
5. UI 层只能观测行为；精确调度参数（SM-2 系数等）需抓包
