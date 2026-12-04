# -*- coding: utf-8 -*-
"""独立复核：不信任页面，重新从 xlsx 读一遍，把每个数对出来。"""
import re, json, collections, io, sys
import openpyxl

import os
SRC = os.environ.get("EVAL_XLSX", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "AI项目测试_精简版.xlsx"))  # 原始 xlsx 未随仓库发布，用环境变量 EVAL_XLSX 指定
DATA_JS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data.js")

fails = []
def check(name, cond, detail=""):
    print(("  OK   " if cond else "  FAIL ") + name + ("" if cond else "  << " + str(detail)))
    if not cond:
        fails.append(name + " " + str(detail))

# ---------- 1. 读原始表 ----------
wb = openpyxl.load_workbook(SRC, data_only=True)
ws = wb["02_测试记录表"]
raw = []
for r in ws.iter_rows(min_row=2, values_only=True):
    if r[0] is None: continue
    raw.append(dict(id=int(r[0]), product=str(r[1]).strip(), q=str(r[2]).strip(),
                    phrasing=str(r[3]).strip(), judged=str(r[6]).strip(),
                    errtype=str(r[7]).strip(), basis=str(r[8]).strip()))

print("== 1. 原始表结构 ==")
check("72 行", len(raw) == 72, len(raw))
check("判定只有三档", set(x["judged"] for x in raw) == {"正确","部分正确","错误"},
      set(x["judged"] for x in raw))
check("题号 8 类", set(x["q"] for x in raw) == {"Q%d"%i for i in range(1,9)}, set(x["q"] for x in raw))
check("产品 3 个", set(x["product"] for x in raw) == {"文心一言","豆包","DeepSeek"}, set(x["product"] for x in raw))

# 每格组合唯一（8题×3问法×3产品）
combos = [(x["product"],x["q"],x["phrasing"]) for x in raw]
check("72 个组合互不重复", len(set(combos)) == 72, len(set(combos)))

# ---------- 2. 读 data.js ----------
print("\n== 2. data.js 与原始表逐行对齐 ==")
txt = io.open(DATA_JS, encoding="utf-8").read()
m = re.search(r"window\.EVAL_DATA\s*=\s*(\{.*\});", txt, re.S)
check("data.js 能解析出 JSON", bool(m))
D = json.loads(m.group(1))
rows = D["rows"]
check("data.js 72 行", len(rows) == 72, len(rows))

by_key_raw = {(x["product"],x["q"],x["phrasing"]): x for x in raw}
mismatch = []
for row in rows:
    src = by_key_raw.get((row["product"],row["q"],row["phrasing"]))
    if not src:
        mismatch.append(("缺行", row["id"])); continue
    if src["judged"] != row["judged"]:
        mismatch.append(("判定不符", row["id"], src["judged"], row["judged"]))
    if src["errtype"] != row["errtype"]:
        mismatch.append(("错误类型不符", row["id"], src["errtype"], row["errtype"]))
    if src["id"] != row["id"]:
        mismatch.append(("编号错位", row["id"], src["id"]))
check("每行判定/错误类型/编号与 xlsx 一致", not mismatch, mismatch[:5])

numeric = [r for r in rows if "num" in r]
frozen  = [r for r in rows if "num" not in r]
print("     可复算 %d 行 / 冻结 %d 行" % (len(numeric), len(frozen)))
check("可复算行 27", len(numeric) == 27, len(numeric))
check("冻结行 45", len(frozen) == 45, len(frozen))
check("可复算行只出现在 Q3/Q6/Q7", set(r["q"] for r in numeric) == {"Q3","Q6","Q7"},
      set(r["q"] for r in numeric))
check("Q3/Q6/Q7 每题正好 9 行可复算",
      all(sum(1 for r in numeric if r["q"]==q)==9 for q in ("Q3","Q6","Q7")),
      [sum(1 for r in numeric if r["q"]==q) for q in ("Q3","Q6","Q7")])

# ---------- 3. 偏差值与原文对照 ----------
print("\n== 3. 27 个偏差值 vs 依据列原文 ==")
def find_delta(text):
    """从依据里抠出记录的偏差，返回候选值列表"""
    out = []
    for pat, unit in ((r"偏差\s*([+\-−–]?\s*\d+(?:\.\d+)?)\s*%", "%"),
                      (r"偏\s*([+\-−–]?\s*\d+(?:\.\d+)?)\s*km", "km"),
                      (r"偏差\s*([+\-−–]?\s*\d+(?:\.\d+)?)\s*°", "°"),
                      (r"偏\s*([+\-−–]?\s*\d+(?:\.\d+)?)\s*°", "°")):
        for mm in re.finditer(pat, text):
            v = float(mm.group(1).replace("−","-").replace("–","-").replace(" ",""))
            out.append((unit, v, mm.group(0)))
    return out

bad = []
for r in numeric:
    if r["num"]["mode"] != "value": continue
    src = by_key_raw[(r["product"],r["q"],r["phrasing"])]
    cands = [c for c in find_delta(src["basis"]) if c[0] == r["num"]["unit"]]
    d = r["num"]["delta"]
    ok = any(abs(abs(c[1]) - abs(d)) < 0.02 for c in cands)
    if not ok:
        bad.append((r["id"], r["product"], r["q"], d, cands))
check("每个数值偏差都能在原文里找到", not bad, bad[:6])

# ---------- 4. 独立重算判定 ----------
print("\n== 4. 独立重算：1.00× 是否复现 38/20/14 ==")
TOL = {"Q3": (5, 20, "%"), "Q6": (0.5, 5, "km"), "Q7": (0.5, 5, "°")}
def judge(row, scale=1.0):
    n = row.get("num")
    if not n: return row["judged"]
    if n["mode"] == "refuse": return "部分正确"
    if n["mode"] == "range":
        return "正确" if n["lo"] <= 267.6 <= n["hi"] else "部分正确"
    ok, part, _ = TOL[row["q"]]
    d = abs(n["delta"])
    if d <= ok*scale: return "正确"
    if d <= part*scale: return "部分正确"
    return "错误"

SC = {"正确":1,"部分正确":0.5,"错误":0}
def wacc(vals): return sum(SC[v] for v in vals)/len(vals)

j1 = [(judge(r), r) for r in rows]
cnt = collections.Counter(v for v,_ in j1)
check("正确 38", cnt["正确"]==38, cnt["正确"])
check("部分 20", cnt["部分正确"]==20, cnt["部分正确"])
check("错误 14", cnt["错误"]==14, cnt["错误"])
acc = wacc([v for v,_ in j1])
check("整体 66.67%", abs(acc*100-66.6667)<0.01, round(acc*100,2))

# 逐行与人工判定比对
diff = [(r["id"], r["judged"], c) for c,(r) in j1 if c != r["judged"]]
check("1.00× 下逐行一致 72/72", not diff, diff[:8])

byq = collections.defaultdict(list); byp = collections.defaultdict(list); byt = collections.defaultdict(list)
for c, r in j1:
    byq[r["q"]].append(c); byp[r["product"]].append(c); byt[r["phrasing"]].append(c)
exp_q = {"Q1":72.2,"Q2":61.1,"Q3":83.3,"Q4":100,"Q5":100,"Q6":22.2,"Q7":38.9,"Q8":55.6}
got_q = {k: round(wacc(v)*100,1) for k,v in byq.items()}
check("分题型 8 个数", got_q == exp_q, got_q)
got_p = {k: round(wacc(v)*100,1) for k,v in byp.items()}
check("分产品 3 个数", got_p == {"文心一言":72.9,"豆包":64.6,"DeepSeek":62.5}, got_p)
got_t = {k: round(wacc(v)*100,1) for k,v in byt.items()}
check("分问法 3 个数", got_t == {"A 直接问":75.0,"B 加角色":64.6,"C 要求验证":60.4}, got_t)

# ---------- 5. 敏感性数字 ----------
print("\n== 5. 敏感性数字（对 README 里的说法）==")
for s, exp in ((0.6, 62.50), (1.0, 66.67), (1.2, 68.75), (1.4, 68.75), (2.0, 70.14)):
    got = round(wacc([judge(r, s) for r in rows])*100, 2)
    check("松紧 %.2f× = %.2f%%" % (s, exp), abs(got-exp) < 0.02, got)

mov = sum(1 for r in rows if judge(r,0.6) != judge(r,1.0))
check("0.60× 改判 6 行", mov == 6, mov)
check("1.00× 改判 0 行", sum(1 for r in rows if judge(r,1.0)!=r["judged"])==0)

# 排名是否翻
order0 = None; flips = 0
for i in range(0, 33):
    s = 0.4 + i*0.05
    p = collections.defaultdict(list)
    for c, r in [(judge(r,s), r) for r in rows]: p[r["product"]].append(c)
    o = tuple(sorted(p, key=lambda k: -wacc(p[k])))
    if order0 and o != order0: flips += 1
    order0 = o
check("产品排名 0.40×–2.00× 不翻", flips == 0, flips)

# ---------- 6. 一个结构性风险 ----------
print("\n== 6. 结构检查 ==")
q3 = [r for r in rows if r["q"]=="Q3"]
check("Q3 每题都有 num（含区间/拒答）", all("num" in r for r in q3))
check("区间行只有 1 个", sum(1 for r in numeric if r["num"]["mode"]=="range")==1)
check("拒答行只有 2 个（Q6 A/B）",
      sum(1 for r in numeric if r["num"]["mode"]=="refuse")==2,
      sum(1 for r in numeric if r["num"]["mode"]=="refuse"))
check("META 声明与数据一致",
      D["meta"]["numericRows"]==27 and D["meta"]["frozenRows"]==45 and D["meta"]["total"]==72,
      D["meta"])

print("\n" + ("="*50))
if fails:
    print("有 %d 项没过：" % len(fails))
    for f in fails: print("  -", f)
    sys.exit(1)
print("全部通过：%d 项" % 0)
