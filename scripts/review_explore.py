# -*- coding: utf-8 -*-
"""复习流程完整探索器 v2：覆盖自评卡/判定页/义项题/组完成等所有题型"""
import os
import uiautomator2 as u2, re, time, json
from pathlib import Path

# ---------- 可配置项（环境变量优先，便于在不同机器上复用）----------
# MUMU_ADB_ADDR    MuMu 模拟器 ADB 地址，默认 127.0.0.1:7555
# MUMU_ADB_OUT_DIR 日志输出目录，默认项目根的 runs/
DEVICE = os.environ.get("MUMU_ADB_ADDR", "127.0.0.1:7555")
BASE = Path(os.environ.get("MUMU_ADB_OUT_DIR", str(Path(__file__).resolve().parent.parent / "runs")))
BASE.mkdir(parents=True, exist_ok=True)
LOG = BASE / "review_explore_log.jsonl"
d = None  # 惰性连接：import 本模块不要求模拟器在线，run() 时再连接

def snapshot():
    xml = d.dump_hierarchy()
    nodes = []
    for m in re.finditer(r"<node[^>]*/>", xml):
        tag = m.group(0)
        t = re.search(r'text="([^"]+)"', tag)
        r = re.search(r'resource-id="([^"]+)"', tag)
        b = re.search(r'bounds="([^"]+)"', tag)
        nodes.append({
            "text": (t.group(1) if t else "").replace("&#10;", " "),
            "rid": (r.group(1).split("/")[-1] if r else ""),
            "bounds": b.group(1) if b else "",
        })
    return nodes, xml

def get(nodes, rid):
    return next((n["text"] for n in nodes if n["rid"] == rid), None)

def texts_of(nodes):
    return [n["text"] for n in nodes if n["text"].strip()]

def classify(nodes, xml):
    ts = texts_of(nodes)
    rids = [n["rid"] for n in nodes]
    jt = "".join(ts)
    # 组完成/小结
    if "复习完成" in jt or "本组复习" in jt or ("小结" in ts and "下一组" in jt):
        return "GROUP_DONE"
    if "再复习一组" in ts or "休息一下" in ts:
        return "SUMMARY"
    # 主界面
    if "Learn" in ts and "Review" in ts:
        return "MAIN"
    # 复习提醒弹窗
    if "马上复习" in ts or "仍然学习" in ts or "个单词等你来复习" in jt:
        return "DIALOG"
    # 义项题：tv_selectItem + 看答案
    if "tv_selectItem" in rids and "看答案" in ts:
        return "MULTI"
    # 判定页：下一词 + 记错了（有反悔）
    if "下一词" in ts and "记错了" in ts:
        return "JUDGED"
    # 判定页：下一词无记错了（看答案/忘记了 后续）
    if "下一词" in ts and tv_word_exists(nodes):
        return "JUDGED_SIMPLE"
    # 自评卡：认识/模糊/(忘记了|不认识)
    if "认识" in ts and "模糊" in ts and ("忘记了" in ts or "不认识" in ts):
        return "CARD"
    return "OTHER"

def tv_word_exists(nodes):
    return any(n["rid"] == "tv_word" for n in nodes)

def tap(t):
    """按钮 clickable=false 时 d(text).click() 静默失败，改用 bounds 坐标点击"""
    xml = d.dump_hierarchy()
    for m in re.finditer(r"<node[^>]*/>", xml):
        tag = m.group(0)
        tm = re.search(r'text="([^"]*)"', tag)
        bm = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', tag)
        if tm and bm and tm.group(1) == t:
            x1, y1, x2, y2 = int(bm.group(1)), int(bm.group(2)), int(bm.group(3)), int(bm.group(4))
            d.click((x1 + x2) // 2, (y1 + y2) // 2)
            return True
    return False

def log(rec):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

def decide_card(nodes, strategy):
    """返回要点的档位"""
    ts = texts_of(nodes)
    if strategy == "cycle":
        # 用全局计数轮换
        return None
    return strategy

def run(nsteps=200, strategy="know"):
    global d
    if d is None:
        d = u2.connect(DEVICE)  # 惰性连接：真正运行时才连模拟器
    print(f"=== 复习完整探索 {nsteps} 步 | 策略={strategy} ===")
    modes = ["认识", "模糊", "忘记了", "不认识"]
    mi = 0
    from collections import Counter
    ctype = Counter()
    prog_changes = []
    last_prog = None
    for i in range(nsteps):
        nodes, xml = snapshot()
        t = classify(nodes, xml)
        word = get(nodes, "tv_word")
        prog = get(nodes, "tv_learn_status")
        ctype[t] += 1
        rec = {"step": i, "type": t, "word": word, "progress": prog,
               "texts": texts_of(nodes)[:24]}
        action = "none"
        if t == "CARD":
            if strategy == "cycle":
                choice = modes[mi % len(modes)]; mi += 1
            else:
                choice = strategy
            if choice == "忘记了" and not d(text="忘记了").exists: choice = "不认识"
            if choice == "不认识" and not d(text="不认识").exists: choice = "忘记了"
            action = f"choose_{choice}"
            tap(choice)
        elif t in ("JUDGED", "JUDGED_SIMPLE"):
            action = "next_word"
            tap("下一词")
        elif t == "MULTI":
            action = "look_answer"
            tap("看答案")
        elif t == "DIALOG":
            action = "review_now"
            tap("马上复习")
        elif t == "MAIN":
            action = "enter_review"
            tap("Review")
        elif t in ("GROUP_DONE", "SUMMARY"):
            action = "group_end"
            rec["texts"] = texts_of(nodes)[:30]
            log(rec); ctype[t] += 0
            print(f"[{i:03d}] {t} -> {texts_of(nodes)[:15]}")
            break
        elif t == "OTHER":
            action = "dismiss_popup"
            d.click(2100, 300)
        rec["action"] = action
        # 进度追踪
        if prog and "/" in prog:
            cur = int(prog.split("/")[0])
            if last_prog is not None and cur != last_prog:
                prog_changes.append((i, last_prog, cur, action))
            last_prog = cur
        log(rec)
        if i < 30 or i % 20 == 0:
            print(f"[{i:03d}] {t:14} w={str(word):12} prog={prog} act={action}")
        time.sleep(0.55)
    print(f"\n=== 统计 ===")
    print("题型分布:", dict(ctype))
    print(f"进度变化次数: {len(prog_changes)}")
    for ch in prog_changes[:40]:
        print(f"  step{ch[0]}: {ch[1]} -> {ch[2]}  (前步动作={ch[3]})")

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--strategy", default="know")
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    if args.reset and LOG.exists():
        LOG.unlink(); print("log reset")
    run(args.n, args.strategy)
