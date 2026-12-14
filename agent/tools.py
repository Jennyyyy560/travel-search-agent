"""
Agent 可调用的工具：每个工具 = 一个 Python 函数 + 一份给大模型看的 JSON Schema。
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "hotels.db"

DISTRICTS = ["黄浦", "浦东新区", "静安", "徐汇", "长宁", "闵行"]
LANDMARKS = ["外滩", "南京路步行街", "豫园", "人民广场", "陆家嘴", "迪士尼", "浦东机场",
             "静安寺", "徐家汇", "武康路", "虹桥机场", "虹桥火车站"]
TAGS = ["含早餐", "亲子", "免费停车", "健身房", "泳池", "宠物友好", "商务", "江景", "近地铁", "接送机"]
SORTS = {
    "rating": "rating DESC, review_count DESC",
    "price_asc": "price ASC",
    "price_desc": "price DESC",
    "distance": "distance_km ASC",
}

def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def search_hotels(district=None, landmark=None, min_price=None, max_price=None,
                  min_rating=None, min_star=None, tags=None, sort_by="rating", limit=5):
    """按结构化条件查询酒店，返回结果、命中总数和实际执行的 SQL。"""
    where, params = ["1=1"], []
    if district:
        where.append("district = ?"); params.append(district)
    if landmark:
        where.append("landmark = ?"); params.append(landmark)
    if min_price is not None:
        where.append("price >= ?"); params.append(min_price)
    if max_price is not None:
        where.append("price <= ?"); params.append(max_price)
    if min_rating is not None:
        where.append("rating >= ?"); params.append(min_rating)
    if min_star is not None:
        where.append("star >= ?"); params.append(min_star)
    for t in tags or []:
        where.append("(',' || tags || ',') LIKE ?"); params.append(f"%,{t},%")
    cond = " AND ".join(where)
    order = SORTS.get(sort_by, SORTS["rating"])
    limit = max(1, min(int(limit), 10))
    sql = f"SELECT * FROM hotels WHERE {cond} ORDER BY {order} LIMIT {limit}"
    with _conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM hotels WHERE {cond}", params).fetchone()[0]
        rows = [dict(r) for r in conn.execute(sql, params)]
    return {"total_matched": total, "results": rows, "sql": sql, "params": params}

def get_hotel_detail(hotel_id):
    with _conn() as conn:
        row = conn.execute("SELECT * FROM hotels WHERE id = ?", (hotel_id,)).fetchone()
    return dict(row) if row else {"error": f"没有 id={hotel_id} 的酒店"}

def compare_hotels(hotel_ids):
    ids = [int(i) for i in hotel_ids][:5]
    q = ",".join("?" * len(ids))
    with _conn() as conn:
        rows = [dict(r) for r in conn.execute(f"SELECT * FROM hotels WHERE id IN ({q})", ids)]
    return {"hotels": rows}

# ask_clarification 不查数据库，由 agent.py 特殊处理（把问题抛给用户）
TOOL_FUNCS = {
    "search_hotels": search_hotels,
    "get_hotel_detail": get_hotel_detail,
    "compare_hotels": compare_hotels,
}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "search_hotels",
        "description": "在上海酒店库中按条件检索酒店。只填写用户明确表达或可直接推断的条件，不要自己添加用户没提的条件。",
        "parameters": {"type": "object", "properties": {
            "district": {"type": "string", "enum": DISTRICTS, "description": "行政区。用户说的是具体地标时用 landmark，不要两个都填"},
            "landmark": {"type": "string", "enum": LANDMARKS, "description": "地标，例如'南京路'对应'南京路步行街'，'虹桥站/高铁站'对应'虹桥火车站'"},
            "min_price": {"type": "integer", "description": "每晚最低价（元）"},
            "max_price": {"type": "integer", "description": "每晚最高价（元）。'七八百以内'取800"},
            "min_rating": {"type": "number", "description": "最低评分（满分5）"},
            "min_star": {"type": "integer", "description": "最低星级 2-5。'四星以上'取4"},
            "tags": {"type": "array", "items": {"type": "string", "enum": TAGS},
                     "description": "设施/特色标签。带娃->亲子；带猫狗->宠物友好；看黄浦江->江景；自驾停车->免费停车；用户原话出现'商务'或提到开会/办公->商务；只说'出差'而没有这些词时不加商务"},
            "sort_by": {"type": "string", "enum": list(SORTS), "description": "排序，默认不填。只有用户明确要求时才填：'最便宜/从低到高'->price_asc，'最贵'->price_desc，'最近/按距离'->distance，'评分最高/口碑最好'->rating。'附近''旁边'只表示地点，不代表按距离排序"},
            "limit": {"type": "integer", "description": "返回数量，默认5，最多10"},
        }},
    }},
    {"type": "function", "function": {
        "name": "get_hotel_detail",
        "description": "查看某家酒店的完整信息",
        "parameters": {"type": "object", "properties": {"hotel_id": {"type": "integer"}}, "required": ["hotel_id"]},
    }},
    {"type": "function", "function": {
        "name": "compare_hotels",
        "description": "对比多家酒店（2-5家）的价格、评分、距离和设施",
        "parameters": {"type": "object", "properties": {"hotel_ids": {"type": "array", "items": {"type": "integer"}}}, "required": ["hotel_ids"]},
    }},
    {"type": "function", "function": {
        "name": "ask_clarification",
        "description": "用户没有给出任何位置信息（行政区或地标）时，先调用它向用户追问，不要直接搜索",
        "parameters": {"type": "object", "properties": {"question": {"type": "string", "description": "要问用户的问题"}}, "required": ["question"]},
    }},
]
