#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
不背单词 - 完整自动化学习器 v3（颜色分析反推答案 + 全流程记录）

核心机制：
  CHOICE 阶段：有答案→点正确项；无答案→点第1项探测
  JUDGE  阶段：等动画稳定→截图+颜色分析→定位青绿正确项→存取答案
  SELF   阶段：点"认识"（计入连续答对）
  STUDY  阶段：点"下一词"/"继续"

颜色判据（判定界面行背景采样）：
  绿>20%  = 正确项  RGB≈(152,198,188)
  红>20%  = 错误项  RGB≈(225,157,156)
  否则    = 干扰项  RGB≈(225,219,221)

用法：
  python bbdc_v3.py status
  python bbdc_v3.py run --n 30          # 跑 n 步
  python bbdc_v3.py full --maxwords 120 # 跑完整组直到完成
  python bbdc_v3.py answers
"""
import os
import re, json, time, argparse, sys
from datetime import datetime
from pathlib import Path
import uiautomator2 as u2
from PIL import Image

# ---------- 可配置项（环境变量优先，便于在不同机器上复用）----------
# MUMU_ADB_ADDR   MuMu 模拟器 ADB 地址，默认 127.0.0.1:7555
# BBDC_PKG        目标 App 包名
# MUMU_ADB_OUT_DIR 日志/答案库/截图输出目录，默认项目根的 runs/
DEVICE = os.environ.get("MUMU_ADB_ADDR", "127.0.0.1:7555")
PKG = os.environ.get("BBDC_PKG", "cn.com.langeasy.LangEasyLexis")
BASE = Path(os.environ.get("MUMU_ADB_OUT_DIR", str(Path(__file__).resolve().parent.parent / "runs")))
BASE.mkdir(parents=True, exist_ok=True)
LOG = BASE / "bbdc_unknown_log.jsonl"
ANS = BASE / "bbdc_v3_answers.json"
SHOT = BASE / "v3_shots"
SHOT.mkdir(parents=True, exist_ok=True)


# ---------- 基础 ----------
def connect():
    return u2.connect(DEVICE)

def norm(w):
    return re.sub(r'[·\s\-\.]', '', w or '').lower()

def clean(s):
    """去掉词性前缀和空白，保留中文释义"""
    return re.sub(r'\s+', '', re.sub(r'^(?:[a-z]+\.\s*)+', '', s or ''))

def load_answers():
    return json.loads(ANS.read_text(encoding="utf-8")) if ANS.exists() else {}

def save_answers(a):
    ANS.write_text(json.dumps(a, ensure_ascii=False, indent=2), encoding="utf-8")

def log(rec):
    rec["ts"] = datetime.now().isoformat()
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


# ---------- UI 解析 ----------
def parse(d):
    elems = []
    xml = d.dump_hierarchy()
    for m in re.finditer(r'<node[^>]*/>', xml):
        tag = m.group(0)
        def a(name):
            r = re.search(name + r'="([^"]*)"', tag)
            return r.group(1) if r else ""
        text = a("text") or a("content-desc")
        if not text:
            continue
        elems.append({
            "text": text,
            "rid": a("resource-id").split("/")[-1],
            "bounds": a("bounds"),
            "clickable": a("clickable") == "true",
        })
    return elems, xml


def bounds_nums(b):
    return list(map(int, re.findall(r'\d+', b)))

def _dismiss_popup(d):
    """若释义弹窗出现，点击右上空白关闭（点击后防误触）"""
    xml = d.dump_hierarchy()
    if "word_display" in xml or "查看详细释义" in xml:
        d.click(2100, 300)
        time.sleep(0.25)
        return True
    return False

def tap_bounds(d, bounds):
    n = bounds_nums(bounds)
    d.click((n[0]+n[2])//2, (n[1]+n[3])//2)
    time.sleep(0.4)
    _dismiss_popup(d)

def tap_text(d, text):
    o = d(text=text)
    if o.exists:
        o.click()
        time.sleep(0.4)
        _dismiss_popup(d)
        return True
    return False


def _parse_summary(e):
    """从小结页提取每个词的答错次数"""
    words = [x["text"] for x in e if x["rid"] == "tv_word"]
    stats = [x["text"] for x in e if x["rid"] == "tv_status"]
    tip = next((x["text"] for x in e if x["rid"] == "bottom_tip"), "")
    return {"words": words, "wrong_counts": stats, "tip": tip,
            "pairs": list(zip(words, stats))}


def status(d):
    e, xml = parse(d)
    ids = {}
    for x in e:
        ids.setdefault(x["rid"], []).append(x)
    texts = [x["text"] for x in e]

    word_nodes = ids.get("tv_word", [])
    word = word_nodes[0]["text"] if word_nodes else None
    progress = (ids.get("tv_learn_status") or [{}])[0].get("text")
    count_hint = next((x["text"] for x in e if x["rid"] == "text" and "答对" in x["text"]), None)

    has_select = any(x["rid"] == "tv_selectItem" for x in e) and "看答案" in texts
    has_judge = "继续" in texts and any(x["rid"] == "tv_word_meaning" for x in e)
    has_self = "认识" in texts and "不认识" in texts
    has_sentence = any(x["rid"] in ("main_en_sentence", "tv_interpretItem_meaning") for x in e)
    has_next = "下一词" in texts
    has_main = "Learn" in texts and "Review" in texts
    # 复习提醒弹窗
    has_dialog = "仍然学习" in texts or "马上复习" in texts
    # 组完成 / 小结 / 拼写放弃确认
    joined = "".join(texts)
    has_group_done = "单词辨识完成" in joined
    has_summary = "快速回顾本组单词" in joined or ("今日已学" in joined and "再学一组" in joined)
    has_spell_quit = "确定放弃拼写测试吗" in joined
    has_spell = "et_spell_input" in [x["rid"] for x in e] or "tv_interpretItem_meaning" in ids and "确认" in texts
    # 单词释义弹窗：点单词触发，遮挡学习页，需点空白关闭
    has_popup = "word_display" in ids or "c_more_detail" in ids or "查看详细释义" in joined

    if has_popup: t = "POPUP"
    elif has_spell_quit: t = "SPELL_QUIT"
    elif has_group_done: t = "GROUP_DONE"
    elif has_summary: t = "SUMMARY"
    elif has_dialog: t = "DIALOG"
    elif has_main: t = "MAIN"
    elif has_self: t = "SELF"
    elif has_judge: t = "JUDGE"
    elif has_next and not has_sentence: t = "STUDY2"
    elif has_sentence or has_next: t = "STUDY"
    elif has_select: t = "CHOICE"
    else: t = "UNKNOWN"

    return {
        "type": t, "word": word, "progress": progress, "count_hint": count_hint,
        "options": [x["text"] for x in ids.get("tv_selectItem", [])],
        "option_nodes": ids.get("tv_selectItem", []),
        "judge_words": [x["text"] for x in word_nodes],
        "judge_meanings": [x["text"] for x in ids.get("tv_word_meaning", [])],
        "buttons": [x["text"] for x in e if x["clickable"] and x["text"]],
        "all_texts": texts,
        "main_btns": [x["text"] for x in e if x["rid"] == "main_btn"],
        "summary": _parse_summary(e) if has_summary else None,
        "elements": e, "xml": xml,
    }


# ---------- 颜色分析 ----------
def row_color(img, bounds):
    """返回 (绿占比, 红占比) —— 用 crop+getdata 批量处理加速"""
    n = bounds_nums(bounds)
    x1, y1, x2, y2 = n
    sx1, sx2 = max(x1, 700), min(x2, 1850)
    # 每行只采样中心一条水平带（y中点±10），足够判定背景色
    yc = (y1 + y2) // 2
    crop = img.crop((sx1, yc-10, sx2, yc+10))
    pixels = list(crop.getdata())
    greens = reds = 0
    for R, G, B in pixels:
        if G > R+20 and G >= B and R < 190:
            greens += 1
        elif R > G+40 and R > B+40:
            reds += 1
    total = len(pixels)
    if total == 0:
        return 0.0, 0.0
    return greens/total*100, reds/total*100


def analyze_judge(d, st, tag):
    """判定界面：截图+颜色分析，返回正确释义"""
    time.sleep(0.65)  # 等动画稳定
    img = d.screenshot().convert("RGB")
    img.save(SHOT / f"{tag}.png")
    # 重新解析（动画稳定后 DOM 变化）
    e, xml = parse(d)
    rows = []
    for m in re.finditer(r'<node[^>]*/>', xml):
        tnode = m.group(0)
        rt = re.search(r'text="([^"]+)"', tnode)
        rr = re.search(r'resource-id="([^"]+)"', tnode)
        rb = re.search(r'bounds="([^"]+)"', tnode)
        if not (rt and rr and rb):
            continue
        rid = rr.group(1).split("/")[-1]
        if rid in ("tv_word_meaning", "tv_selectItem"):
            rows.append({"text": rt.group(1), "rid": rid, "bounds": rb.group(1)})
    result = {"correct": None, "chosen": None, "rows": []}
    for row in rows:
        g, r = row_color(img, row["bounds"])
        label = "correct" if g > 20 else ("chosen" if r > 20 else "distractor")
        row["color"] = label
        row["green"] = round(g, 1)
        row["red"] = round(r, 1)
        result["rows"].append(row)
        if label == "correct":
            result["correct"] = clean(row["text"])
        elif label == "chosen":
            result["chosen"] = clean(row["text"])
    return result


# ---------- 主循环 ----------
_last_choice = {"word": None, "opts": []}
_step_count = 0

def step(d, answers, verbose=True):
    global _last_choice, _step_count
    _step_count += 1
    st = status(d)
    t, word = st["type"], st["word"]
    rec = {"step": _step_count, "type": t, "word": word,
           "progress": st["progress"], "hint": st["count_hint"],
           "options": st["options"], "buttons": st["buttons"]}
    if verbose:
        print(f"\n[{_step_count}][{t}] word={word} prog={st['progress']} hint={st['count_hint']}")

    if t == "POPUP":
        # 释义弹窗遮挡：点击右上空白区关闭
        if verbose: print("  释义弹窗 -> 点击空白关闭")
        d.click(2100, 300)
        time.sleep(0.35)
        rec["action"] = "close_popup"
        log(rec); return st, "POPUP"

    if t == "SPELL_QUIT":
        if verbose: print("  拼写放弃确认 -> 放弃")
        tap_text(d, "放弃")
        rec["action"] = "spell_quit"
        log(rec); return st, "SPELL_QUIT"

    if t == "GROUP_DONE":
        # 勾选"学习时不再拼写"以跳过拼写支线，然后点小结
        chk = d(resourceId=PKG + ":id/spell_check")
        if chk.exists and not chk.info.get("checked", False):
            try: chk.click()
            except: pass
        time.sleep(0.2)
        if verbose: print("  组完成 -> 小结(跳过拼写)")
        tap_text(d, "小结")
        rec["action"] = "group_done_to_summary"
        log(rec); return st, "GROUP_DONE"

    if t == "SUMMARY":
        if verbose: print(f"  小结 -> 再学一组 | 答错统计: {st['summary']['pairs']}")
        rec["action"] = "next_group"
        rec["summary"] = st["summary"]
        log(rec)
        tap_text(d, "再学一组")
        return st, "SUMMARY"

    if t == "DIALOG":
        if verbose: print("  弹窗 -> 仍然学习")
        tap_text(d, "仍然学习")
        rec["action"] = "dismiss_dialog"
        log(rec); return st, "DIALOG"

    if t == "MAIN":
        if verbose: print("  主界面 -> Learn")
        tap_text(d, "Learn"); time.sleep(0.6)
        rec["action"] = "enter_learn"
        log(rec); return st, "MAIN"

    if t == "CHOICE":
        opts = st["options"]
        _last_choice = {"word": word, "opts": list(opts)}
        corr = answers.get(norm(word))
        elems = [x for x in st["elements"] if x["rid"] == "tv_selectItem"]
        if corr and elems:
            idx = next((i for i, o in enumerate(opts) if clean(o) == clean(corr)), None)
            if idx is not None:
                if verbose: print(f"  -> 答对(库): {opts[idx]}")
                tap_bounds(d, elems[idx]["bounds"])
                rec["action"] = f"correct_{idx}"
                rec["correct_option"] = opts[idx]
                log(rec); return st, "CHOICE"
            if verbose: print(f"  -> 库答案未匹配 corr={corr} opts={opts}")
        # 未知 -> 探测选第1项
        if elems:
            if verbose: print(f"  -> 探测选第1项: {opts[0] if opts else '?'}")
            tap_bounds(d, elems[0]["bounds"])
            rec["action"] = "probe_select0"
            log(rec); return st, "CHOICE"
        rec["action"] = "no_option"; log(rec); return st, "CHOICE"

    if t == "JUDGE":
        tag = f"judge_{_step_count:04d}_{norm(word) or 'na'}"
        ja = analyze_judge(d, st, tag)
        target_word = _last_choice["word"] or word
        if ja["correct"] and target_word:
            key = norm(target_word)
            answers[key] = ja["correct"]
            save_answers(answers)
            if verbose:
                print(f"  -> 颜色反推正确: {ja['correct']} (错误项={ja['chosen']}, 词={target_word})")
                for r in ja["rows"]:
                    print(f"       {r['color']:10} 绿{r['green']:5.1f}% 红{r['red']:5.1f}%  {r['text'][:20]}")
        else:
            if verbose: print(f"  -> 颜色分析未定位正确项: {ja['rows']}")
        tap_text(d, "继续")
        rec["action"] = "continue"
        rec["color_analysis"] = ja
        log(rec); return st, "JUDGE"

    if t == "SELF":
        if verbose: print("  第3遍自评 -> 不认识(实验)")
        tap_text(d, "不认识")
        rec["action"] = "self_unknown"
        log(rec); return st, "SELF"

    if t in ("STUDY", "STUDY2"):
        mbtns = st.get("main_btns", [])
        btn = "下一词" if "下一词" in mbtns else ("继续" if "继续" in mbtns else None)
        if verbose: print(f"  学习页 main_btns={mbtns} -> {btn}")
        if btn:
            tap_text(d, btn)
        rec["action"] = "next_word"
        log(rec); return st, t

    if verbose:
        print("  未知界面, buttons=", st["buttons"], "texts=", [x["text"] for x in st["elements"]][:12])
    rec["action"] = "unknown"; log(rec); return st, "UNKNOWN"


def run(n):
    answers = load_answers()
    counts = {}
    for i in range(n):
        _, t = step(d_global, answers)
        counts[t] = counts.get(t, 0) + 1
        time.sleep(0.35)
    print(f"\n=== 完成 {n} 步 ===")
    print("题型分布:", counts)
    print(f"答案库: {len(answers)} 词 | 日志: {LOG}")


def full(maxgroups=11, maxsteps=3000):
    """跑完整组：以 GROUP_DONE 事件计组数，直到完成 maxgroups 组"""
    answers = load_answers()
    counts = {}
    groups_done = 0
    summaries = []
    for i in range(maxsteps):
        st, t = step(d_global, answers, verbose=(groups_done == 0 and i < 40) or (i % 25 == 0))
        counts[t] = counts.get(t, 0) + 1
        if t == "GROUP_DONE":
            groups_done += 1
            print(f"\n  ===== 第 {groups_done} 组辨识完成 =====")
        if t == "SUMMARY" and st.get("summary"):
            summaries.append({"group": groups_done, **st["summary"]})
            print(f"  第 {groups_done} 组小结: {st['summary']['pairs']}")
        if groups_done >= maxgroups:
            print(f"\n达到目标: 完成 {groups_done} 组")
            break
        time.sleep(0.28)
    print(f"\n=== 全流程完成 ===")
    print("题型分布:", counts)
    print(f"完成组数: {groups_done}/{maxgroups}")
    print(f"答案库: {len(answers)} 词 | 日志: {LOG}")
    # 保存小结汇总
    (BASE / "group_summaries.json").write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    return counts, groups_done


d_global = None

def main():
    global d_global
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["status", "run", "full", "answers", "reset"])
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--maxwords", type=int, default=120)
    ap.add_argument("--maxgroups", type=int, default=11)
    ap.add_argument("--maxsteps", type=int, default=3000)
    args = ap.parse_args()
    d_global = connect()
    if args.action == "status":
        print(json.dumps(status(d_global), ensure_ascii=False, indent=2))
    elif args.action == "run":
        run(args.n)
    elif args.action == "full":
        full(args.maxgroups, args.maxsteps)
    elif args.action == "answers":
        print(json.dumps(load_answers(), ensure_ascii=False, indent=2))
    elif args.action == "reset":
        ANS.write_text("{}", encoding="utf-8")
        if LOG.exists(): LOG.unlink()
        print("reset done")


if __name__ == "__main__":
    main()
