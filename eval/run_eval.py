"""
离线评估：用 50 条测试 query 跑 Agent，统计意图解析与任务完成情况，输出报告。
运行：python eval/run_eval.py
输出：eval/results.json（逐条明细） + eval/report.md（汇总报告，可直接用于写分析）
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from agent import TravelSearchAgent  # noqa: E402

CATEGORY_NAMES = {"simple": "简单条件", "multi": "多条件组合", "colloquial": "口语化表达",
                  "sort": "排序意图", "vague": "信息不足需追问", "no_result": "无结果需放宽"}
IGNORE = {"limit"}  # 不参与比对的参数


def check_slots(expected, actual):
    """逐个槽位比对。返回 (正确槽位数, 期望槽位数, 错误说明列表)"""
    errors, correct = [], 0
    for k, v in expected.items():
        a = actual.get(k)
        if k == "tags":
            ok = set(v) == set(a or [])
        elif k == "sort_by" and v == "rating":
            ok = a in (None, "rating")  # rating 是默认排序
        else:
            ok = a == v or (isinstance(v, (int, float)) and a is not None and float(a) == float(v))
        if ok:
            correct += 1
        else:
            errors.append(f"{k}: 期望 {v}，实际 {a}")
    # 多余条件（用户没提却加上的）
    for k, a in actual.items():
        if k in IGNORE or k in expected or a in (None, [], ""):
            continue
        if k == "sort_by" and a == "rating":
            continue
        errors.append(f"多余条件 {k}={a}")
    return correct, len(expected), errors


def main():
    cases = json.loads((ROOT / "eval" / "test_queries.json").read_text(encoding="utf-8"))
    agent = TravelSearchAgent()
    records = []

    for c in cases:
        agent.reset()
        try:
            r = agent.run(c["query"], on_clarify=None)
        except Exception as e:
            r = {"status": "error", "answer": str(e), "trace": [], "latency": 0}
        searches = [s for s in r["trace"] if s["tool"] == "search_hotels"]
        exp = c["expected"]
        rec = {**c, "status": r["status"], "trace": r["trace"], "latency": r["latency"],
               "answer": r["answer"], "n_tool_calls": len(r["trace"])}

        if exp.get("clarify"):
            # 追问有两种形式：调用 ask_clarification 工具，或不检索、直接用问句反问用户
            ans = r["answer"] or ""
            asked = r["status"] == "clarify" or (r["status"] == "answer" and ("？" in ans or "?" in ans))
            rec["pass"] = not searches and asked
            if rec["pass"]:
                rec["errors"] = []
            elif searches:
                rec["errors"] = ["应该追问位置，但直接搜索了"]
            else:
                rec["errors"] = ["没有检索，但也没有向用户追问"]
            rec["slot_correct"], rec["slot_total"] = 0, 0
        elif not searches:
            rec["pass"] = False
            rec["errors"] = ["没有调用 search_hotels" + ("（误追问）" if r["status"] == "clarify" else "")]
            rec["slot_correct"], rec["slot_total"] = 0, len(exp)
        else:
            sc, st, errs = check_slots(exp, searches[0]["args"])
            rec["slot_correct"], rec["slot_total"], rec["errors"] = sc, st, errs
            rec["pass"] = not errs
            if c["category"] == "no_result":
                first_zero = searches[0].get("total_matched") == 0
                relaxed = len(searches) > 1
                rec["relaxed"] = relaxed
                if first_zero and not relaxed:
                    rec["errors"].append("结果为0但没有放宽条件重试")
                    rec["pass"] = False
        records.append(rec)
        print(f"[{c['id']:02d}] {'✅' if rec['pass'] else '❌'} {c['query']}  {'; '.join(rec['errors'])}")

    # ---------- 汇总 ----------
    n = len(records)
    passed = sum(r["pass"] for r in records)
    slot_c = sum(r["slot_correct"] for r in records)
    slot_t = sum(r["slot_total"] for r in records)
    non_vague = [r for r in records if r["category"] != "vague"]
    false_clarify = sum(r["status"] == "clarify" for r in non_vague)
    avg_latency = sum(r["latency"] for r in records) / n
    avg_calls = sum(r["n_tool_calls"] for r in records) / n

    by_cat = defaultdict(lambda: [0, 0])
    for r in records:
        by_cat[r["category"]][0] += r["pass"]
        by_cat[r["category"]][1] += 1

    err_types = defaultdict(int)
    for r in records:
        for e in r["errors"]:
            key = e.split(":")[0].split("=")[0]
            err_types[key] += 1

    lines = [
        "# 旅行搜索 Agent 评估报告\n",
        f"- 测试集：{n} 条 query，覆盖 {len(by_cat)} 类场景",
        f"- **任务通过率**：{passed}/{n} = {passed / n:.0%}",
        f"- **槽位解析准确率**：{slot_c}/{slot_t} = {slot_c / max(slot_t, 1):.0%}",
        f"- 误追问率（不该问却问了）：{false_clarify}/{len(non_vague)} = {false_clarify / len(non_vague):.0%}",
        f"- 平均工具调用次数：{avg_calls:.1f}　平均耗时：{avg_latency:.1f}s\n",
        "## 分场景通过率\n", "| 场景 | 通过 | 通过率 |", "|---|---|---|",
    ]
    for cat, (p, t) in by_cat.items():
        lines.append(f"| {CATEGORY_NAMES.get(cat, cat)} | {p}/{t} | {p / t:.0%} |")
    lines += ["\n## 错误类型分布\n", "| 错误类型 | 次数 |", "|---|---|"]
    for k, v in sorted(err_types.items(), key=lambda x: -x[1]):
        lines.append(f"| {k} | {v} |")
    lines += ["\n## 失败用例明细\n"]
    for r in records:
        if not r["pass"]:
            args = r["trace"][0]["args"] if r["trace"] else {}
            lines.append(f"- [{CATEGORY_NAMES[r['category']]}] **{r['query']}**  \n"
                         f"  解析结果：`{json.dumps(args, ensure_ascii=False)}`  \n"
                         f"  问题：{'；'.join(r['errors'])}")

    (ROOT / "eval" / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "eval" / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines[:6]))
    print("\n完整报告已保存到 eval/report.md")


if __name__ == "__main__":
    main()
