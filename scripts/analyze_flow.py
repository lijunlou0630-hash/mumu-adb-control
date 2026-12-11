#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""分析 bbdc_v3_log.jsonl，产出流程统计数据供报告使用"""
import os
import json, re
from pathlib import Path
from collections import Counter, defaultdict

# 日志目录与主学习脚本保持一致，可用 MUMU_ADB_OUT_DIR 覆盖
BASE = Path(os.environ.get("MUMU_ADB_OUT_DIR", str(Path(__file__).resolve().parent.parent / "runs")))
LOG = BASE / "bbdc_v3_log.jsonl"
ANS = BASE / "bbdc_v3_answers.json"

recs = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
answers = json.loads(ANS.read_text(encoding="utf-8")) if ANS.exists() else {}

print("=" * 60)
print("不背单词 学习流程分析")
print("=" * 60)
print(f"总步数: {len(recs)}")

# 题型分布
tc = Counter(r["type"] for r in recs)
print("\n[题型分布]")
for t, n in tc.most_common():
    print(f"  {t:12} {n:4} ({n/len(recs)*100:.1f}%)")

# 动作分布
ac = Counter(r.get("action") for r in recs)
print("\n[动作分布]")
for a, n in ac.most_common():
    print(f"  {str(a):22} {n}")

# 颜色分析结果统计
color_rows = []
for r in recs:
    ca = r.get("color_analysis")
    if ca:
        color_rows.append(ca)
print(f"\n[颜色反推] 共 {len(color_rows)} 次判定")
correct_found = sum(1 for c in color_rows if c.get("correct"))
print(f"  成功定位正确项: {correct_found}/{len(color_rows)}")
print(f"  答案库累计: {len(answers)} 词")

# 探测 vs 复用
probe = ac.get("probe_select0", 0)
reuse = sum(v for k, v in ac.items() if isinstance(k, str) and k.startswith("correct_"))
print(f"\n[答题策略] 探测选第1项: {probe} 次 | 用库答案答对: {reuse} 次")

# 组完成情况
groups = [r for r in recs if r.get("action") == "group_done_to_summary"]
summaries = [r for r in recs if r.get("action") == "next_group" and r.get("summary")]
print(f"\n[组完成] {len(groups)} 组")
all_wrong = []
for i, s in enumerate(summaries, 1):
    pairs = s["summary"]["pairs"]
    wrongs = []
    for w, ws in pairs:
        m = re.search(r'(\d+)', ws)
        if m: wrongs.append(int(m.group(1)))
    all_wrong += wrongs
    print(f"  第{i}组: {len(pairs)}词 答错{wrongs} 平均{sum(wrongs)/len(wrongs):.1f}")

if all_wrong:
    print(f"\n[答错次数统计] 总词数{len(all_wrong)} 平均{sum(all_wrong)/len(all_wrong):.2f} "
          f"最多{max(all_wrong)} 最少{min(all_wrong)}")
    wc = Counter(all_wrong)
    print("  分布:", dict(sorted(wc.items())))

# SELF 路径统计
self_know = ac.get("self_know", 0)
print(f"\n[自评] 第3遍'认识': {self_know} 次")

# 计数提示样本
hints = [r["hint"] for r in recs if r.get("hint")]
print(f"\n[计数提示] 出现 {len(hints)} 次, 不同文案:")
for h in sorted(set(hints)):
    print(f"  - {h}")

# 题型序列（前60步）
print("\n[题型序列(前60步)]")
seq = " ".join(r["type"][:2] for r in recs[:60])
print("  ", seq)

# 保存统计
stats = {
    "total_steps": len(recs),
    "type_counts": dict(tc),
    "action_counts": {str(k): v for k, v in ac.items()},
    "color_judges": len(color_rows),
    "color_success": correct_found,
    "answers_count": len(answers),
    "probe_count": probe,
    "reuse_count": reuse,
    "groups_completed": len(groups),
    "all_wrong_counts": all_wrong,
    "hints": sorted(set(hints)),
}
(BASE / "flow_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n统计已保存: flow_stats.json")
