# Travel Search Agent · 上海酒店智能检索助手

基于大模型 Function Calling 的酒店搜索 Agent：把自然语言需求解析为结构化检索条件，调用 SQL 工具检索酒店；信息不足时主动追问，零结果时自动放宽条件；并配有 50 条测试集的离线评估。

> 酒店数据为程序生成的模拟数据（`data/build_db.py`），酒店名称均为虚构。

## 架构

```
用户 query
   │
   ▼
LLM（意图解析 + 决策）──► ask_clarification ──► 追问用户
   │ function calling
   ├──► search_hotels  ──► SQLite（参数化 SQL）
   ├──► get_hotel_detail
   └──► compare_hotels
   │
   ▼  工具结果回填，循环直到给出最终推荐（最多 6 步）
最终回答 + 执行链路日志（logs/queries.jsonl）
```

## 目录

| 路径 | 作用 |
|---|---|
| `data/build_db.py` | 生成模拟酒店库（12 个地标、6 个区、10 种设施标签） |
| `agent/tools.py` | 工具函数 + 给模型的 JSON Schema |
| `agent/agent.py` | Agent 主循环、System Prompt |
| `app.py` | 命令行对话，`--debug` 显示调用链路和 SQL |
| `eval/test_queries.json` | 50 条测试 query，6 类场景 |
| `eval/run_eval.py` | 评估脚本，输出 `eval/report.md` |

## 运行（VS Code）

```bash
python -m venv .venv
# Mac:      source .venv/bin/activate
# Windows:  .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # Windows 用: copy .env.example .env，然后填入 API Key
python data/build_db.py       # 生成数据库
python app.py --debug         # 对话
python eval/run_eval.py       # 跑评估
```
