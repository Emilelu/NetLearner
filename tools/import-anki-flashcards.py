# -*- coding: utf-8 -*-
"""把 Udemy CCNA 课程的 Anki 卡组（.apkg）转成 NetLearner 的 fill 题库。

用法: python apkg2pool.py <项目根目录>
产物: <项目根>/questions/generated/ccna-flash-pool.json
"""
import html
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import zipfile

COURSE = r"D:\Udemy - Master Cisco CCNA 200-301 Comprehensive All-in-One Course 2025-3"

DOMAIN_RULES = [
    ("Security Fundamentals", ["security", "acl", "aaa", "vpn", "port security",
                               "dhcp snooping", "dynamic arp"]),
    ("Automation", ["automation", "json", "xml", "yaml", "rest api", "sdn",
                    "ansible", "puppet", "chef", "cloud", "virtualization"]),
    ("IP Services", ["nat", "dhcp", "dns", "ntp", "snmp", "syslog", "ssh",
                     "ftp", "tftp", "qos", "cdp", "lldp"]),
    ("IP Connectivity", ["routing", "static", "ospf", "eigrp", "rip", "fhrp",
                         "first hop", "life of a packet"]),
    ("Network Access", ["vlan", "trunk", "dtp", "vtp", "spanning", "stp",
                        "etherchannel", "switch interfaces", "ethernet",
                        "interfaces and cables", "lan architecture",
                        "wireless", "wlan"]),
    ("Network Fundamentals", ["network devices", "osi", "tcp", "udp", "ipv4",
                              "subnetting", "subnet", "cli", "ipv6",
                              "wan architecture", "welcome", "mega lab"]),
]

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t\u00a0]+")


def clean(s):
    s = s.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = s.replace("\x1f", " ")
    s = WS_RE.sub(" ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def domain_of(folder):
    low = folder.lower()
    for dom, keys in DOMAIN_RULES:
        for k in keys:
            if k in low:
                return dom
    return "Network Fundamentals"


def first_alt(back):
    """答案取第一义：'A / B'、'A|B'、'A 或 B'。"""
    b = clean(back)
    for sep in [" / ", "|", " 或 ", " or "]:
        if sep in b:
            b = b.split(sep)[0]
    b = b.strip(" .。;；,")
    return b


def cloze_of(text):
    """{{c1::答案::提示}} → (带空格的题干, 答案列表)。"""
    ans = []

    def rep(m):
        a = m.group(1)
        ans.append(clean(a))
        return "______"

    body = re.sub(r"\{\{c\d+::(.*?)(?:::.*?)?\}\}", rep, text)
    return body, ans


def load_notes(path):
    z = zipfile.ZipFile(path)
    name = "collection.anki21" if "collection.anki21" in z.namelist() else "collection.anki2"
    data = z.read(name)
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        con = sqlite3.connect(tmp)
        rows = con.execute("select id, flds from notes order by id").fetchall()
        con.close()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    return rows


def main():
    root = sys.argv[1]
    out = []
    stats = {"decks": 0, "notes": 0, "cloze": 0, "bracket": 0, "qa": 0,
             "skip_img": 0, "skip_long": 0, "skip_other": 0}
    folders = sorted(d for d in os.listdir(COURSE) if os.path.isdir(os.path.join(COURSE, d)))
    for folder in folders:
        fdir = os.path.join(COURSE, folder)
        dom = domain_of(folder)
        for fn in sorted(os.listdir(fdir)):
            if not fn.lower().endswith(".apkg"):
                continue
            stats["decks"] += 1
            deck = re.sub(r"^\d+\.\s*", "", fn).replace(".apkg", "")
            deck = re.sub(r"^Day \d+\s*", "", deck).strip()
            concept = re.sub(r"[^a-z0-9]+", "-", deck.lower()).strip("-")[:40] or "ccna-topic"
            try:
                notes = load_notes(os.path.join(fdir, fn))
            except Exception as e:  # noqa: BLE001
                print("  ! 读取失败", fn, e)
                continue
            for nid, flds in notes:
                stats["notes"] += 1
                parts = flds.split("\x1f")
                front = parts[0] if parts else ""
                back = parts[1] if len(parts) > 1 else ""
                if "<img" in front.lower() or "<img" in back.lower():
                    stats["skip_img"] += 1
                    continue
                qtext, ans = None, None
                if "{{c" in front:
                    body, alist = cloze_of(front)
                    qtext, ans = clean(body), (alist[0] if alist else "")
                    stats["cloze"] += 1
                elif "[...]" in front:
                    qtext = clean(front.replace("[...]", "______"))
                    ans = first_alt(back)
                    stats["bracket"] += 1
                elif front.strip().endswith("?"):
                    qtext = clean(front)
                    ans = first_alt(back)
                    stats["qa"] += 1
                else:
                    stats["skip_other"] += 1
                    continue
                if not qtext or not ans or len(ans) > 80:
                    stats["skip_long"] += 1
                    continue
                expl = clean(back)
                out.append({
                    "id": "ccna-flash-%d" % len(out),
                    "conceptId": "concept-%s" % concept,
                    "concept": deck,
                    "domain": dom,
                    "difficulty": "easy" if stats["qa"] else "medium",
                    "source": "udemy-ccna-2025-flashcards",
                    "tags": ["ccna", "200-301", "flashcard", folder.split(" - ")[0]],
                    "type": "fill",
                    "variants": [{
                        "text": qtext,
                        "options": [],
                        "answer": ans,
                        "explanation": expl[:400],
                    }],
                })
    dst = os.path.join(root, "questions", "generated", "ccna-flash-pool.json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    payload = {
        "_meta": {
            "title": "CCNA 200-301 课程闪卡（Udemy 2025-3）",
            "syllabusVersion": "CCNA-200301-flash-v1",
            "generatedFrom": "Master Cisco CCNA 200-301 Comprehensive All-in-One Course 2025-3",
            "generatedAt": "2026-12-07",
            "questionCount": len(out),
            "sourceNote": "由课程 Anki 卡组转写为填空题，答案取卡片正面/背面的第一个义项。",
        },
        "questions": out,
    }
    with io.open(dst, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print(json.dumps(stats, ensure_ascii=False))
    print("写出", dst, len(out), "题")


if __name__ == "__main__":
    main()
