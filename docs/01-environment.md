# 01 · 环境搭建

## 1. 模拟器选型

| 模拟器 | ADB 端口 | 是否可用 |
|---|---|---|
| MuMu 12（网易）| 7555 / 16384 | ✅ 本项目实测环境，Android 15 / SDK 35 / x86_64 |
| 雷电 | 5555 | ✅ 需在设置开 ADB 调试 |
| 夜神 | 62001 | ✅ |
| BlueStacks | 5555 | ✅ |
| 应用宝电脑版（Androws）| — | ❌ 封闭无 ADB，不可用 |

## 2. ADB 连接

MuMu 自带 ADB，路径：

```
<MUMU_INSTALL_DIR>\nx_main\adb.exe
```

连接命令：

```bash
"<MUMU_INSTALL_DIR>\nx_main\adb.exe" connect 127.0.0.1:7555
"<MUMU_INSTALL_DIR>\nx_main\adb.exe" devices
```

输出应包含：

```
127.0.0.1:7555    device
```

若连接失败：

1. 确认模拟器已完全启动（不是加载中）
2. 在模拟器设置里开启「ADB 调试」
3. 尝试备选端口 `16384`
4. `adb kill-server` 后重新 connect

## 3. Python 环境

```bash
python --version          # 3.9+，实测 3.13
pip install -r requirements.txt
python -c "import uiautomator2, PIL; print('ok')"
```

## 4. 验证连通

```bash
python scripts/bbdc_v3.py status
```

应输出当前界面的 JSON 识别结果（`type` / `word` / `buttons` / `all_texts` 等），说明 ADB 通道已打通。

## 5. 输出目录

默认输出到项目根的 `runs/`（已加入 .gitignore）。可用环境变量覆盖：

```bash
MUMU_ADB_OUT_DIR=D:\my-runs python scripts/bbdc_v3.py status
```
