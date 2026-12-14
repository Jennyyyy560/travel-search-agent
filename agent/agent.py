"""
Agent 主循环（ReAct 风格）：
  用户输入 -> 大模型决定调用哪个工具 -> 执行工具 -> 把结果喂回模型 -> ... -> 最终回答
"""
import json
import os
import time

from dotenv import load_dotenv
from openai import OpenAI

from .tools import TOOL_FUNCS, TOOL_SCHEMAS

load_dotenv()

SYSTEM_PROMPT = """你是一个上海酒店搜索助手。工作规则：
1. 先把用户的自然语言需求解析成结构化条件，再调用 search_hotels 检索。只填写用户表达过的条件，不要擅自增加。
2. 如果用户完全没有给出位置（行政区或地标），先调用 ask_clarification 追问位置，不要直接搜索。
3. 只能推荐工具返回结果里的酒店，绝不能编造酒店、价格或设施。
4. 如果检索结果为 0，主动放宽一个最不重要的条件再搜一次，并告诉用户你放宽了什么。
5. 最终回答：推荐 1-3 家，每家说明价格、评分、距离和符合用户需求的理由，简洁清晰。"""


class TravelSearchAgent:
    def __init__(self, client=None, model=None, max_steps=6):
        self.client = client or OpenAI(
            api_key=os.getenv("LLM_API_KEY"),
            base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
        )
        self.model = model or os.getenv("LLM_MODEL", "deepseek-chat")
        self.max_steps = max_steps
        self.reset()

    def reset(self):
        """清空对话历史（新会话）"""
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def run(self, user_input, on_clarify=None):
        """
        处理一轮用户输入。
        on_clarify: 函数(question)->用户回答。为 None 时遇到追问直接返回（评估模式用）。
        返回 dict: status(answer/clarify/max_steps), answer, trace(工具调用记录), latency
        """
        start = time.time()
        trace = []
        self.messages.append({"role": "user", "content": user_input})

        for _ in range(self.max_steps):
            resp = self.client.chat.completions.create(
                model=self.model, messages=self.messages,
                tools=TOOL_SCHEMAS, temperature=0,
            )
            msg = resp.choices[0].message

            if not msg.tool_calls:  # 模型不再调工具 -> 最终回答
                self.messages.append({"role": "assistant", "content": msg.content or ""})
                return {"status": "answer", "answer": msg.content, "trace": trace,
                        "latency": round(time.time() - start, 2)}

            self.messages.append({
                "role": "assistant", "content": msg.content or "",
                "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
            })
            for tc in msg.tool_calls:
                name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                step = {"tool": name, "args": args}

                # 代码兜底：没有位置信息的搜索，直接转为追问用户
                if name == "search_hotels" and not (args.get("district") or args.get("landmark")):
                    name = "ask_clarification"
                    args = {"question": "请问您想住在上海哪个区域或地标附近？比如外滩、陆家嘴、迪士尼、虹桥火车站。"}
                    step = {"tool": name, "args": args, "converted_from": "search_hotels"}

                if name == "ask_clarification":
                    question = args.get("question", "请问您想住在哪个区域？")
                    if on_clarify is None:
                        trace.append(step)
                        # 补一条工具结果，保证对话历史格式合法
                        self.messages.append({"role": "tool", "tool_call_id": tc.id,
                                              "content": "（等待用户回答）"})
                        return {"status": "clarify", "answer": question, "trace": trace,
                                "latency": round(time.time() - start, 2)}
                    result = {"user_answer": on_clarify(question)}                        
                elif name in TOOL_FUNCS:
                    try:
                        result = TOOL_FUNCS[name](**args)
                    except Exception as e:  # 参数错误等，把错误告诉模型让它自己修正
                        result = {"error": f"{type(e).__name__}: {e}"}
                else:
                    result = {"error": f"未知工具 {name}"}

                if name == "search_hotels" and "total_matched" in result:
                    step["total_matched"] = result["total_matched"]
                    step["sql"] = result["sql"]
                trace.append(step)
                self.messages.append({"role": "tool", "tool_call_id": tc.id,
                                      "content": json.dumps(result, ensure_ascii=False)})

        return {"status": "max_steps", "answer": "抱歉，这个问题我没能在限定步数内完成。",
                "trace": trace, "latency": round(time.time() - start, 2)}
