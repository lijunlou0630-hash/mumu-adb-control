# -*- coding: utf-8 -*-
"""复习间隔对照实验：同一组内对不同词施加不同档位，抓小结的 tv_status 间隔文案"""
import os
import uiautomator2 as u2, re, time, json, sys
from pathlib import Path

# ---------- 可配置项（环境变量优先，便于在不同机器上复用）----------
# MUMU_ADB_ADDR    MuMu 模拟器 ADB 地址，默认 127.0.0.1:7555
# MUMU_ADB_OUT_DIR 日志输出目录，默认项目根的 runs/
DEVICE = os.environ.get("MUMU_ADB_ADDR", "127.0.0.1:7555")
BASE = Path(os.environ.get("MUMU_ADB_OUT_DIR", str(Path(__file__).resolve().parent.parent / "runs")))
BASE.mkdir(parents=True, exist_ok=True)
d = None  # 惰性连接：import 本模块不要求模拟器在线，run() 时再连接

def dump():
    return d.dump_hierarchy()

def nodes_of(xml):
    out=[]
    for m in re.finditer(r"<node[^>]*/>", xml):
        tag=m.group(0)
        t=re.search(r'text="([^"]*)"',tag); r=re.search(r'resource-id="([^"]+)"',tag)
        b=re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',tag)
        out.append({"text":(t.group(1) if t else "").replace("&#10;"," "),
                    "rid":(r.group(1).split("/")[-1] if r else ""),
                    "b":(int(b.group(1)),int(b.group(2)),int(b.group(3)),int(b.group(4))) if b else None})
    return out

def tapcoord(ts):
    for n in nodes_of(dump()):
        if n["text"]==ts and n["b"]:
            x1,y1,x2,y2=n["b"]; d.click((x1+x2)//2,(y1+y2)//2); return True
    return False

def tap_rid_coord(rid_suffix):
    for n in nodes_of(dump()):
        if n["rid"]==rid_suffix and n["b"]:
            x1,y1,x2,y2=n["b"]; d.click((x1+x2)//2,(y1+y2)//2); return True
    return False

def run(card_plan=None, maxsteps=180):
    """card_plan: 列表，按CARD出现顺序指定档位，超出则用认识"""
    global d
    if d is None:
        d = u2.connect(DEVICE)  # 惰性连接：真正运行时才连模拟器
    card_plan = card_plan or []
    card_i = 0
    trace=[]
    print(f"=== 间隔对照实验 | CARD档位计划={card_plan} ===")
    for i in range(maxsteps):
        xml=dump(); ns=nodes_of(xml)
        ts=[n["text"] for n in ns if n["text"].strip()]
        jt="".join(ts)
        # 组完成
        if "本组单词辨识完成" in jt or "强化拼写" in ts:
            print(f"[{i:03d}] GROUP_DONE")
            tapcoord("小结"); time.sleep(1.0)
            break
        # 小结页
        if "快速回顾本组单词" in jt:
            print(f"[{i:03d}] SUMMARY - 抓间隔")
            break
        # 主界面
        if "Learn" in ts and "Review" in ts:
            tapcoord("Review"); time.sleep(1.0); continue
        # 复习提醒弹窗
        if "马上复习" in ts:
            tapcoord("马上复习"); time.sleep(1.0); continue
        # CARD 自评卡
        if "认识" in ts and "模糊" in ts and ("忘记了" in ts or "不认识" in ts):
            # 当前词的拼写（CARD卡tv_word带不带中点不确定，尝试所有text节点找英文词）
            choice = card_plan[card_i] if card_i < len(card_plan) else "认识"
            card_i += 1
            if choice=="忘记了" and "忘记了" not in ts: choice="不认识"
            if choice=="不认识" and "不认识" not in ts: choice="忘记了"
            tapcoord(choice)
            trace.append({"step":i,"type":"CARD","choice":choice})
            if card_i<=len(card_plan)+2:
                print(f"[{i:03d}] CARD#{card_i} -> {choice}")
            time.sleep(0.55); continue
        # MULTI 义项题
        if any(n["rid"]=="tv_selectItem" for n in ns) and "看答案" in ts:
            tapcoord("看答案")
            trace.append({"step":i,"type":"MULTI","choice":"看答案"})
            time.sleep(0.55); continue
        # 判定页 下一词/记错了
        if "下一词" in ts:
            tapcoord("下一词")
            trace.append({"step":i,"type":"JUDGED"})
            time.sleep(0.55); continue
        # 继续
        if "继续" in ts:
            tapcoord("继续")
            time.sleep(0.55); continue
        # 其他：点空白
        d.click(2100,300); time.sleep(0.3)
    # 抓小结间隔
    time.sleep(0.5)
    xml=dump(); ns=nodes_of(xml)
    words=[n["text"] for n in ns if n["rid"]=="tv_word"]
    status=[n["text"] for n in ns if n["rid"]=="tv_status"]
    pairs=list(zip(words,status))
    print(f"\n=== 间隔结果 ({len(pairs)}词) ===")
    from collections import Counter
    print("间隔分布:", dict(Counter(status)))
    for w,s in pairs:
        print(f"  {w:18} -> {s}")
    Path(BASE/"review_interval_trace.json").write_text(json.dumps({"plan":card_plan,"trace":trace,"pairs":pairs},ensure_ascii=False,indent=2),encoding="utf-8")
    return pairs

if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("--plan",default="模糊,忘记了")
    ap.add_argument("--n",type=int,default=180)
    args=ap.parse_args()
    plan=[x.strip() for x in args.plan.split(",") if x.strip()]
    run(plan,args.n)
