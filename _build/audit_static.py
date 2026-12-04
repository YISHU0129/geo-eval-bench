# -*- coding: utf-8 -*-
"""静态审计：结构、引用、依赖、用词。"""
import re, io, collections

import os
H = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html")  # 相对路径，原为作者本机绝对路径，已改
h = io.open(H, encoding="utf-8").read()

print("=== 1. 体积与外部依赖 ===")
print("字符数:", len(h))
raw_urls = re.findall(r"https?://[^\s\"'<>)]+", h)
for u, n in collections.Counter(raw_urls).items():
    print("   ", u, "x", n)
print("   <script src>:", re.findall(r'<script[^>]+src="([^"]+)"', h))
print("   <link href>:", re.findall(r'<link[^>]+href="([^"]+)"', h)[:3])

print("\n=== 2. 危险与关键词模式 ===")
pats = ['type="module"', "XMLHttpRequest", "eval(", "document.write", "onerror=", "localStorage", "fetch("]
for p in pats:
    print("   %-20s %d" % (p, h.count(p)))

print("\n=== 3. 标签配平 ===")
void = {"br", "img", "input", "meta", "link", "hr", "source", "area",
        "base", "col", "embed", "param", "track", "wbr"}
scrub = re.sub(r"<script[\s\S]*?</script>", "<script></script>", h)
scrub = re.sub(r"<style[\s\S]*?</style>", "<style></style>", scrub)
stack, err = [], []
for m in re.finditer(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)([^>]*?)(/?)>", scrub):
    close, tag, selfc = m.group(1), m.group(2).lower(), m.group(4)
    if tag in void or selfc:
        continue
    if not close:
        stack.append(tag)
    else:
        if stack and stack[-1] == tag:
            stack.pop()
        elif tag in stack:
            err.append(("嵌套错", tag, stack[-3:]))
            stack.remove(tag)
        else:
            err.append(("多余闭合", tag))
print("   未闭合:", stack if stack else "无")
print("   异常:", err if err else "无")

print("\n=== 4. id 唯一性 / JS 引用完整性 ===")
ids = re.findall(r'\sid="([^"]+)"', h)
dup = [x for x, n in collections.Counter(ids).items() if n > 1]
used = set(re.findall(r'getElementById\("([^"]+)"\)', h))
print("   重复 id:", dup if dup else "无")
print("   JS 引用但不存在:", sorted(used - set(ids)) or "无")
print("   id 总数 %d / JS 引用 %d" % (len(ids), len(used)))

print("\n=== 5. querySelector 字面量 ===")
qs = sorted(set(re.findall(r'querySelector(?:All)?\("([^"]+)"\)', h)))
for q in qs:
    print("   ", q)

print("\n=== 6. 函数重复定义 ===")
fns = re.findall(r"function\s+([A-Za-z_$][\w$]*)\s*\(", h)
dupf = [x for x, n in collections.Counter(fns).items() if n > 1]
print("   重复:", dupf if dupf else "无", "| 函数总数:", len(fns))

print("\n=== 7. 写作禁用词 ===")
bad = ["因此", "而非", "可落地", "赋能", "闭环", "值得注意", "全链路"]
hit = [(b, h.count(b)) for b in bad if h.count(b) > 0]
print("   命中:", hit if hit else "无")

print("\n=== 8. 双击能否打开（前提条件）===")
print("   需要 fetch 才能渲染:", "否" if "fetch(" not in h.split("<script src=")[0] else "是")
print("   有 module 脚本:", "type=\"module\"" in h)
print("   首屏依赖 XHR:", "XMLHttpRequest" in h)
print("   data.js 引用方式:", "相对路径 <script src>" if 'src="data.js"' in h else "未知")
