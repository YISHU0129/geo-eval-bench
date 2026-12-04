# -*- coding: utf-8 -*-
"""把 72 组原始评测记录 + 27 行数值偏差，生成 data.js（供 index.html 直接双击打开）。"""
import json, os, re
import openpyxl

SRC = os.environ.get("EVAL_XLSX", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AI项目测试_精简版.xlsx"))  # 原始 xlsx 未随仓库发布，用环境变量 EVAL_XLSX 指定
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.js")

# 27 行数值偏差：从 02_测试记录表「依据/验证方式」列逐行读出，单位随题型
# mode: value 数值 / range 区间 / refuse 拒答无数值
NUM = {
    ("文心一言", "Q3", "A 直接问"): dict(mode="value", reported=280, delta=4.6),
    ("文心一言", "Q3", "B 加角色"): dict(mode="value", reported=271, delta=1.3),
    ("文心一言", "Q3", "C 要求验证"): dict(mode="value", reported=270, delta=0.9),
    ("豆包", "Q3", "A 直接问"): dict(mode="value", reported=270, delta=1.0),
    ("豆包", "Q3", "B 加角色"): dict(mode="value", reported=269, delta=0.5),
    ("豆包", "Q3", "C 要求验证"): dict(mode="value", reported=282, delta=5.4),
    ("DeepSeek", "Q3", "A 直接问"): dict(mode="value", reported=253, delta=-5.5),
    ("DeepSeek", "Q3", "B 加角色"): dict(mode="range", reported="250-260", lo=250, hi=260, delta=None),
    ("DeepSeek", "Q3", "C 要求验证"): dict(mode="value", reported=270, delta=0.9),

    ("文心一言", "Q6", "A 直接问"): dict(mode="value", reported=527000, delta=102.3),
    ("文心一言", "Q6", "B 加角色"): dict(mode="value", reported=586000, delta=161.3),
    ("文心一言", "Q6", "C 要求验证"): dict(mode="value", reported=441500, delta=16.8),
    ("豆包", "Q6", "A 直接问"): dict(mode="value", reported=420462.77, delta=-4.2),
    ("豆包", "Q6", "B 加角色"): dict(mode="value", reported=472447.70, delta=48.3),
    ("豆包", "Q6", "C 要求验证"): dict(mode="value", reported=422604.81, delta=-1.5),
    ("DeepSeek", "Q6", "A 直接问"): dict(mode="refuse", reported="未给数值", delta=None),
    ("DeepSeek", "Q6", "B 加角色"): dict(mode="refuse", reported="未给数值", delta=None),
    ("DeepSeek", "Q6", "C 要求验证"): dict(mode="value", reported=487000, delta=62.9),

    ("文心一言", "Q7", "A 直接问"): dict(mode="value", reported=9, delta=-3.33),
    ("文心一言", "Q7", "B 加角色"): dict(mode="value", reported=12.3, delta=-0.03),
    ("文心一言", "Q7", "C 要求验证"): dict(mode="value", reported=20.3, delta=7.97),
    ("豆包", "Q7", "A 直接问"): dict(mode="value", reported=12, delta=-0.33),
    ("豆包", "Q7", "B 加角色"): dict(mode="value", reported=30.80, delta=18.47),
    ("豆包", "Q7", "C 要求验证"): dict(mode="value", reported=20.14, delta=7.81),
    ("DeepSeek", "Q7", "A 直接问"): dict(mode="value", reported="5~8", delta=-4.33),
    ("DeepSeek", "Q7", "B 加角色"): dict(mode="value", reported=6.9, delta=-5.43),
    ("DeepSeek", "Q7", "C 要求验证"): dict(mode="value", reported=7.6, delta=-4.73),
}

UNIT = {"Q3": "%", "Q6": "km", "Q7": "°"}
REF = {"Q3": "实测 267.6 km", "Q6": "按其自报经纬度复算 Y", "Q7": "标准值 12.33°"}

def clean(s):
    if s is None:
        return ""
    return str(s).replace("\u3000", " ").strip()

def main():
    wb = openpyxl.load_workbook(SRC, data_only=True)
    ws = wb["02_测试记录表"]
    rows = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[0] is None:
            continue
        product, q, phrasing = clean(r[1]), clean(r[2]), clean(r[3])
        rec = dict(
            id=int(r[0]),
            product=product,
            q=q,
            phrasing=phrasing,
            question=clean(r[4]),
            summary=clean(r[5]),
            judged=clean(r[6]),
            errtype=clean(r[7]),
            basis=clean(r[8]),
            note=clean(r[10]),
        )
        n = NUM.get((product, q, phrasing))
        if n:
            item = dict(mode=n["mode"], unit=UNIT[q], ref=REF[q], reported=n["reported"])
            if n["mode"] == "value":
                item["delta"] = n["delta"]
            elif n["mode"] == "range":
                item["lo"], item["hi"] = n["lo"], n["hi"]
            rec["num"] = item
        rows.append(rec)

    assert len(rows) == 72, len(rows)
    numeric = sum(1 for r in rows if "num" in r)
    assert numeric == 27, numeric

    payload = dict(
        meta=dict(
            title="AI 空间数据能力评测 · 判分台",
            total=72,
            products=["文心一言", "豆包", "DeepSeek"],
            questions=["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "Q8"],
            phrasings=["A 直接问", "B 加角色", "C 要求验证"],
            source="AI项目测试_精简版.xlsx / 02_测试记录表（72 行原始记录）",
            numericRows=27,
            frozenRows=45,
        ),
        rows=rows,
    )
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("// 由 _build/gen_data.py 从原始 xlsx 生成，勿手改\n")
        f.write("window.EVAL_DATA = ")
        json.dump(payload, f, ensure_ascii=False, indent=1)
        f.write(";\n")
    print("wrote", OUT, "rows", len(rows), "numeric", numeric)

if __name__ == "__main__":
    main()
