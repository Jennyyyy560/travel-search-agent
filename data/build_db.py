"""
生成模拟的上海酒店数据库 (data/hotels.db)。
数据为程序随机生成的模拟数据，酒店名称均为虚构，仅用于 Agent 开发与评估。
运行：python data/build_db.py
"""
import random
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "hotels.db"
random.seed(42)

# 地标 -> 所属行政区
LANDMARKS = {
    "外滩": "黄浦", "南京路步行街": "黄浦", "豫园": "黄浦", "人民广场": "黄浦",
    "陆家嘴": "浦东新区", "迪士尼": "浦东新区", "浦东机场": "浦东新区",
    "静安寺": "静安",
    "徐家汇": "徐汇", "武康路": "徐汇",
    "虹桥机场": "长宁",
    "虹桥火车站": "闵行",
}

BRANDS = ["栖云", "澜庭", "青禾", "拾光", "云舍", "半山", "枫丹", "海棠", "星澜", "遇见", "望舒", "听澜"]
SUFFIX = {2: ["快捷酒店", "便捷酒店"], 3: ["精选酒店", "酒店"], 4: ["花园酒店", "臻选酒店"], 5: ["大酒店", "国际酒店"]}
PRICE_RANGE = {2: (150, 350), 3: (250, 550), 4: (450, 1000), 5: (900, 2500)}

def make_tags(landmark: str, star: int) -> list[str]:
    p = {
        "含早餐": 0.5 + 0.08 * (star - 2),
        "亲子": 0.7 if landmark == "迪士尼" else 0.2,
        "免费停车": 0.35,
        "健身房": 0.15 + 0.2 * (star - 2),
        "泳池": 0.0 if star <= 2 else 0.12 * (star - 2),
        "宠物友好": 0.15,
        "商务": 0.6 if landmark in ("陆家嘴", "虹桥机场", "虹桥火车站") else 0.25,
        "江景": 0.45 if landmark in ("外滩", "陆家嘴") else 0.0,
        "近地铁": 0.0 if landmark in ("浦东机场", "迪士尼") else 0.6,
        "接送机": 0.75 if landmark in ("浦东机场", "虹桥机场", "虹桥火车站") else 0.0,
    }
    return [t for t, prob in p.items() if random.random() < prob]

def build():
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE hotels (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            district TEXT NOT NULL,
            landmark TEXT NOT NULL,
            distance_km REAL NOT NULL,
            star INTEGER NOT NULL,
            price INTEGER NOT NULL,
            rating REAL NOT NULL,
            review_count INTEGER NOT NULL,
            tags TEXT NOT NULL
        )""")
    rows, hid = [], 1
    for landmark, district in LANDMARKS.items():
        for _ in range(random.randint(20, 30)):
            star = random.choices([2, 3, 4, 5], weights=[3, 4, 3, 2])[0]
            lo, hi = PRICE_RANGE[star]
            price = random.randint(lo, hi)
            if landmark in ("外滩", "陆家嘴", "迪士尼"):
                price = int(price * 1.2)
            rating = round(min(4.9, max(3.6, random.gauss(3.9 + 0.2 * (star - 2), 0.25))), 1)
            name = f"{random.choice(BRANDS)}{landmark}{random.choice(SUFFIX[star])}"
            rows.append((hid, name, district, landmark, round(random.uniform(0.1, 3.0), 1),
                         star, price, rating, random.randint(30, 5000),
                         ",".join(make_tags(landmark, star))))
            hid += 1
    conn.executemany("INSERT INTO hotels VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()
    print(f"已生成 {len(rows)} 家模拟酒店 -> {DB_PATH}")

if __name__ == "__main__":
    build()
