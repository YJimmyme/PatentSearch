"""產生示範用的虛構專利資料 sample_patents.json。

所有公司名稱、發明人、專利號碼皆為虛構，僅供體驗工具流程，
與任何真實專利或公司無關。以固定亂數種子產生，結果可重現。

用法：python examples/generate_sample.py
"""

from __future__ import annotations

import json
import os
import random

random.seed(20260716)

APPLICANTS_TW = [
    "旭日能源股份有限公司", "光宇綠能科技股份有限公司", "晶陽半導體股份有限公司",
    "永晴光電股份有限公司", "騰暉太陽能股份有限公司",
]
APPLICANTS_EN = [
    "SunCore Materials Inc.", "GreenVolt Energy Corp.", "Heliotech GmbH",
    "Nichiyo Denki K.K.", "Hanbit Solar Co., Ltd.",
]
INVENTORS_TW = ["林志明", "陳雅婷", "王建宏", "張美玲", "李俊賢", "黃淑芬",
                "吳宗翰", "劉思涵", "蔡承翰", "鄭家豪"]
INVENTORS_EN = ["James Park", "Emily Sato", "Michael Braun", "Anna Kim",
                "David Chen", "Yuki Tanaka"]

# (IPC, 技術主題, 中文標題模板, 英文標題模板, 權重曲線類型)
TECH = [
    ("H01L 31/042", "silicon",
     "矽晶太陽能電池{}結構", "Silicon solar cell with {}", "flat"),
    ("H01L 31/054", "concentrator",
     "聚光型太陽能電池{}裝置", "Concentrator photovoltaic {}", "decline"),
    ("H01L 31/18", "process",
     "太陽能電池{}製造方法", "Method for manufacturing solar cell {}", "flat"),
    ("H10K 30/50", "perovskite",
     "鈣鈦礦太陽能電池{}及其製法", "Perovskite solar cell with {}", "rise"),
    ("H02S 40/34", "inverter",
     "太陽能模組{}電力調節裝置", "Photovoltaic module {} power conditioning", "flat"),
    ("H02S 20/32", "mounting",
     "太陽能板{}支架系統", "Solar panel mounting system with {}", "flat"),
    ("H01G 9/20", "dye",
     "染料敏化太陽能電池{}電極", "Dye-sensitized solar cell {} electrode", "decline"),
    ("C01B 33/02", "material",
     "太陽能級多晶矽{}純化方法", "Purification of solar-grade silicon {}", "decline"),
    ("H01L 31/0216", "coating",
     "太陽能電池抗反射{}鍍膜", "Anti-reflective coating {} for solar cells", "flat"),
    ("H02J 3/38", "grid",
     "太陽能發電{}併網控制系統", "Grid-tied photovoltaic {} control system", "rise"),
]

FEATURES_ZH = ["背接觸", "雙面受光", "薄膜化", "低溫", "高效率", "可撓式",
               "奈米結構", "多接面", "自清潔", "模組化"]
FEATURES_EN = ["passivation layer", "textured surface", "tandem junction",
               "flexible substrate", "quantum dot layer", "self-cleaning surface",
               "bifacial design", "thin-film stack", "nano-wire array",
               "heterojunction"]

ABSTRACT_ZH = ("本創作揭示一種{feat}之{topic}技術，藉由改良{aspect}，"
               "提升光電轉換效率並降低製造成本。實施例顯示轉換效率可達"
               "{eff}%，適用於屋頂型與地面型太陽能發電系統。")
ABSTRACT_EN = ("A photovoltaic device comprising a {feat} is disclosed. "
               "The improved {aspect} increases power conversion efficiency "
               "up to {eff}% while reducing manufacturing cost, suitable for "
               "rooftop and utility-scale solar power installations.")
ASPECTS_ZH = ["電極結構", "封裝材料", "鈍化層", "透明導電層", "串接製程"]
ASPECTS_EN = ["electrode structure", "encapsulation", "passivation",
              "transparent conductive layer", "interconnection process"]

YEARS = list(range(2018, 2026))
COUNTRY_POOL = ["TW"] * 5 + ["US"] * 3 + ["JP"] * 2 + ["CN"] * 2 + ["KR"]


def weight(curve: str, year: int) -> float:
    t = (year - YEARS[0]) / (len(YEARS) - 1)   # 0..1
    if curve == "rise":
        return 0.25 + 1.9 * t * t
    if curve == "decline":
        return 1.3 - 0.9 * t
    return 1.0


def main() -> None:
    records = []
    serial = {c: 100000 for c in set(COUNTRY_POOL)}
    for year in YEARS:
        base = 14 + round(6 * (year - YEARS[0]) / (len(YEARS) - 1))
        for _ in range(base):
            ipc, topic, zh_tpl, en_tpl, curve = random.choices(
                TECH, weights=[weight(c, year) for *_, c in TECH])[0]
            country = random.choice(COUNTRY_POOL)
            zh = country in ("TW", "CN")
            serial[country] += random.randint(3, 97)
            doc_id = f"{country}{year % 100}{serial[country]}" \
                if country == "TW" else f"{country}{year}{serial[country]}"
            month, day = random.randint(1, 12), random.randint(1, 28)
            app_date = f"{year}-{month:02d}-{day:02d}"
            pub_year = year + random.choice([1, 1, 2])
            pub_date = (f"{pub_year}-{random.randint(1, 12):02d}-"
                        f"{random.randint(1, 28):02d}")
            if zh:
                feat = random.choice(FEATURES_ZH)
                title = zh_tpl.format(feat)
                abstract = ABSTRACT_ZH.format(
                    feat=feat, topic="太陽能電池" if "solar" not in topic else topic,
                    aspect=random.choice(ASPECTS_ZH),
                    eff=random.randint(18, 31))
                applicant = random.choice(APPLICANTS_TW)
                inventors = random.sample(INVENTORS_TW, random.randint(1, 3))
            else:
                feat = random.choice(FEATURES_EN)
                title = en_tpl.format(feat)
                abstract = ABSTRACT_EN.format(
                    feat=feat, aspect=random.choice(ASPECTS_EN),
                    eff=random.randint(18, 31))
                applicant = random.choice(APPLICANTS_EN)
                inventors = random.sample(INVENTORS_EN, random.randint(1, 3))
            applicants = [applicant]
            if random.random() < 0.15:  # 少數共同申請
                pool = APPLICANTS_TW + APPLICANTS_EN
                other = random.choice([a for a in pool if a != applicant])
                applicants.append(other)
            extra_ipc = random.sample(
                [c for c, *_ in TECH if c != ipc], k=random.randint(0, 1))
            records.append({
                "doc_id": doc_id,
                "title": title,
                "abstract": abstract,
                "applicants": applicants,
                "inventors": inventors,
                "ipc": [ipc] + extra_ipc,
                "app_date": app_date,
                "pub_date": pub_date,
                "country": country,
                "kind": random.choice(["A", "A", "B"]),
                "url": "",
            })
    out = os.path.join(os.path.dirname(__file__), "sample_patents.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=1)
    print(f"已產生 {len(records)} 筆示範資料 → {out}")


if __name__ == "__main__":
    main()
