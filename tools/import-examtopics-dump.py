#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把 Examtopics 200-301 真题批次（b1..b7.json）转成 NetLearner 的 pool 格式。

用法:
    export PYTHONIOENCODING=utf-8
    python convert.py <NetLearner 仓库根目录>

产出:
    questions/generated/ccna-dump-pool.json
    questions/images/ccna-dump/<sha1前16位>.jpg   （同图去重）
"""
import base64
import hashlib
import html
import io
import json
import os
import re
import sys
from collections import Counter

BATCHES = [f"b{i}.json" for i in range(1, 8)]

# dump 里的域 → 项目统一的 6 个官方域（index.json 的 weightings 用这套键）
DOMAIN_MAP = {
    "Automation and Programmability": "Automation",
    "Network Fundamentals": "Network Fundamentals",
    "Network Access": "Network Access",
    "IP Connectivity": "IP Connectivity",
    "IP Services": "IP Services",
    "Security Fundamentals": "Security Fundamentals",
}

RE_SPACES = re.compile(r"[ \t\u00a0]+")
RE_BLANK = re.compile(r"\n{3,}")
RE_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
RE_CODE = re.compile(r"`([^`]+)`")
RE_HEAD = re.compile(r"^#{1,6}\s*(.+)$")
RE_UL = re.compile(r"^\s*[-*•]\s+(.+)$")
RE_OL = re.compile(r"^\s*(\d{1,2})[.、)]\s+(.+)$")


def esc(s):
    return html.escape(s, quote=False)


def clean_prompt(text):
    """题干：压空白、保留换行（转 <br>）、转义 HTML。"""
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    t = RE_SPACES.sub(" ", t)
    t = RE_BLANK.sub("\n\n", t).strip()
    t = esc(t)
    return t.replace("\n", "<br>")


def clean_option(text):
    t = RE_SPACES.sub(" ", text.replace("\r\n", "\n").replace("\n", " ")).strip()
    return esc(t)


def md_to_html(md):
    """中文 explanation 的轻量 markdown → HTML。"""
    if not md:
        return ""
    md = md.replace("\r\n", "\n").replace("\r", "\n")
    md = RE_SPACES.sub(" ", md)

    # markdown 表格单独处理
    lines = md.split("\n")
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if line.strip().startswith("|") and re.match(r"^\s*\|[\s:|-]+\|\s*$", nxt or ""):
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            rows = []
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append("<table class=\"q-expl-table\"><thead><tr>" +
                       "".join(f"<th>{inline(c)}</th>" for c in header) +
                       "</tr></thead><tbody>" +
                       "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows) +
                       "</tbody></table>")
            continue
        out.append(line)
        i += 1
    md = "\n".join(out)

    # 块级
    html_lines = []
    in_ul = False
    for raw in md.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            html_lines.append("")
            continue
        m_head = RE_HEAD.match(line)
        m_ul = RE_UL.match(line)
        m_ol = RE_OL.match(line)
        if line.lstrip().startswith("<table"):
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            html_lines.append(line)
            continue
        if m_ul:
            if not in_ul:
                html_lines.append("<ul>")
                in_ul = True
            html_lines.append(f"<li>{inline(m_ul.group(1))}</li>")
            continue
        if m_ol:
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            html_lines.append(f"<p>{inline(m_ol.group(1) + '. ' + m_ol.group(2))}</p>")
            continue
        if m_head:
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            html_lines.append(f"<h4>{inline(m_head.group(1))}</h4>")
            continue
        if in_ul:
            html_lines.append("</ul>")
            in_ul = False
        html_lines.append(f"<p>{inline(line.strip())}</p>")
    if in_ul:
        html_lines.append("</ul>")

    body = "\n".join(html_lines)
    body = re.sub(r"\n{2,}", "\n", body)
    return body.strip()


def inline(s):
    s = esc(s)
    s = RE_BOLD.sub(r"<strong>\1</strong>", s)
    s = RE_CODE.sub(r"<code>\1</code>", s)
    return s


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else "."
    here = os.path.dirname(os.path.abspath(__file__))

    raw = []
    for b in BATCHES:
        p = os.path.join(here, b)
        with open(p, encoding="utf-8") as f:
            raw.extend(json.load(f))

    conv = [q for q in raw if q.get("type") in ("Single Choice", "Multiple Choice") and q.get("options")]
    skipped_drag = sum(1 for q in raw if q.get("type") in ("Drag and Drop", "Drag and drop"))
    skipped_sim = sum(1 for q in raw if q.get("type") and "Simulation" in q["type"])

    out_dir = os.path.join(repo, "questions", "generated")
    img_dir = os.path.join(repo, "questions", "images", "ccna-dump")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(img_dir, exist_ok=True)

    img_written = {}
    img_bytes = 0
    questions = []
    seen_ids = Counter()

    for idx, q in enumerate(conv):
        ans = [a.strip().upper() for a in q.get("answer") or [] if a.strip()]
        if not ans:
            continue
        qtype = "multiple" if len(ans) > 1 else "single"
        domain = DOMAIN_MAP.get(q.get("domain", ""), q.get("domain") or "Network Fundamentals")
        topic = (q.get("topic") or "").strip()

        opts = []
        for o in q["options"]:
            label = str(o.get("label") or "").strip().upper()[:1]
            if not label:
                continue
            opts.append(f"{label}. {clean_option(o.get('text') or '')}")
        if not opts:
            continue

        # 图片：按内容 sha1 去重，落盘成 jpg
        image_rel = None
        data_uri = q.get("image")
        if data_uri and "," in data_uri:
            head, payload = data_uri.split(",", 1)
            blob = base64.b64decode(payload)
            h = hashlib.sha1(blob).hexdigest()[:16]
            if head.startswith("data:image/svg"):
                path = os.path.join(img_dir, h + ".svg")
                if not os.path.exists(path):
                    with open(path, "wb") as f:
                        f.write(blob)
                    img_bytes += len(blob)
                img_written[h] = "questions/images/ccna-dump/" + h + ".svg"
                image_rel = img_written[h]
            elif h not in img_written:
                from PIL import Image
                try:
                    im = Image.open(io.BytesIO(blob))
                    if im.format == "JPEG" and im.mode == "RGB":
                        out = blob
                    else:
                        if im.mode != "RGB":
                            bg = Image.new("RGB", im.size, (255, 255, 255))
                            im = im.convert("RGBA")
                            bg.paste(im, mask=im.split()[-1])
                            im = bg
                        buf = io.BytesIO()
                        im.save(buf, "JPEG", quality=88, optimize=True)
                        out = buf.getvalue()
                    path = os.path.join(img_dir, h + ".jpg")
                    with open(path, "wb") as f:
                        f.write(out)
                    img_written[h] = "questions/images/ccna-dump/" + h + ".jpg"
                    img_bytes += len(out)
                except Exception as e:  # 坏的 base64 就丢掉图，题还留着
                    print("  ! image skip", q.get("qid"), e)
                    img_written[h] = None
            image_rel = img_written.get(h)

        qnum = re.sub(r"\D", "", str(q.get("qid") or "")) or str(idx + 1)
        # 上游批次题号会撞车（同一 Q974 出现在两批里且内容不同），撞了就加 -2/-3 后缀
        seen_ids[qnum] += 1
        suffix = "" if seen_ids[qnum] == 1 else "-" + str(seen_ids[qnum])
        item = {
            "id": "ccna-dump-q" + qnum + suffix,
            "conceptId": "ccna-dump-c" + qnum + suffix,
            "concept": topic or clean_option(q["prompt"])[:60],
            "domain": domain,
            "difficulty": "hard" if qtype == "multiple" else "medium",
            "source": "examtopics-200301-dump",
            "tags": ["真题", "200-301"] + ([topic] if topic else []),
            "type": qtype,
            "variants": [{
                "text": clean_prompt(q["prompt"]),
                "options": opts,
                "answer": ",".join(sorted(ans)),
                "explanation": md_to_html(q.get("explanation") or ""),
            }],
        }
        if image_rel:
            item["image"] = image_rel
        questions.append(item)

    # 按题号排序（同号按后缀）
    def sort_key(x):
        m = re.match(r"ccna-dump-q(\d+)(?:-(\d+))?$", x["id"])
        return (int(m.group(1)), int(m.group(2) or 0))

    questions.sort(key=sort_key)

    pool = {
        "_meta": {
            "target": "CCNA",
            "vendor": "cisco",
            "type": "pool",
            "syllabusVersion": "CCNA-200301-dump-v1.1",
            "totalQuestions": len(questions),
            "lastUpdated": "2026-12-07",
            "source": "Examtopics 200-301 public question set (V1.1 batch q1-q1396)",
            "note": "仅收录单选/多选；拖拽与 Simulation 题无选项结构，未收录。图示题图片在 questions/images/ccna-dump/",
        },
        "questions": questions,
    }

    out_path = os.path.join(out_dir, "ccna-dump-pool.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(pool, f, ensure_ascii=False, separators=(",", ":"))

    size_mb = os.path.getsize(out_path) / 1048576
    print(f"原始 {len(raw)} 题 / 可转换 {len(conv)} 题 / 跳过 drag {skipped_drag} sim {skipped_sim}")
    print(f"写入 {len(questions)} 题 → {out_path} ({size_mb:.2f} MB)")
    print(f"图片 {len([v for v in img_written.values() if v])} 张 去重后 {img_bytes/1048576:.2f} MB")
    print("域分布:", dict(Counter(q["domain"] for q in questions)))
    print("题型:", dict(Counter(q["type"] for q in questions)))
    print("带图:", sum(1 for q in questions if q.get("image")))


if __name__ == "__main__":
    main()
