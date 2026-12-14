"""
命令行对话入口。
运行：python app.py          （普通模式）
     python app.py --debug  （显示每一步工具调用和 SQL，适合截图展示 Agent 链路）
输入 new 开始新会话，输入 exit 退出。每条请求会记录到 logs/queries.jsonl。
"""
import json
import sys
import time
from pathlib import Path

from agent import TravelSearchAgent

LOG = Path(__file__).resolve().parent / "logs" / "queries.jsonl"

def main():
    debug = "--debug" in sys.argv
    agent = TravelSearchAgent()
    LOG.parent.mkdir(exist_ok=True)
    print("🏨 上海酒店搜索 Agent（输入 new 新会话，exit 退出）\n")

    while True:
        q = input("你：").strip()
        if not q:
            continue
        if q.lower() == "exit":
            break
        if q.lower() == "new":
            agent.reset(); print("—— 已开始新会话 ——\n"); continue

        result = agent.run(q, on_clarify=lambda question: input(f"助手（追问）：{question}\n你：").strip())

        if debug:
            print("\n[Agent 执行链路]")
            for i, s in enumerate(result["trace"], 1):
                print(f"  {i}. {s['tool']}({json.dumps(s['args'], ensure_ascii=False)})")
                if "sql" in s:
                    print(f"     SQL: {s['sql']}  -> 命中 {s['total_matched']} 家")
            print(f"  耗时 {result['latency']}s\n")

        print(f"助手：{result['answer']}\n")
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%F %T"), "query": q, **result},
                               ensure_ascii=False) + "\n")

if __name__ == "__main__":
    main()
