# -*- coding: utf-8 -*-
"""把 Udemy 课程里的 Packet Tracer 实验（.pkt）转成 NetLearner 的 lab 题型。

用法: python pkt2lab.py <项目根目录>
产物:
  <项目根>/assets/labs/ccna/*.pkt
  <项目根>/questions/generated/ccna-lab-pool.json
"""
import io
import json
import os
import re
import shutil
import sys

COURSE = r"D:\Udemy - Master Cisco CCNA 200-301 Comprehensive All-in-One Course 2025-3"

DOMAIN_RULES = [
    ("Security Fundamentals", ["security", "acl", "port security", "dhcp snooping", "arp inspection"]),
    ("Automation", ["automation", "json", "rest", "sdn"]),
    ("IP Services", ["nat", "dhcp", "dns", "ntp", "snmp", "syslog", "ssh", "ftp", "tftp", "qos"]),
    ("IP Connectivity", ["routing", "static", "ospf", "eigrp", "rip", "fhrp", "packet"]),
    ("Network Access", ["vlan", "trunk", "stp", "spanning", "etherchannel", "wireless", "dtp", "vtp"]),
]

TASKS = [
    ("troubleshoot", ["先用 ping/traceroute 逐跳定位故障点",
                      "检查相关接口 up/up、IP 与掩码、所属 VLAN",
                      "对照拓扑找出缺失或错误的配置项",
                      "修复后用 show 命令复查并复测连通性"]),
    ("static route", ["为各路由器接口配置地址并 no shutdown",
                      "用 ip route 写出静态路由（含默认路由）",
                      "show ip route 确认 S/S* 条目与下一跳",
                      "两端互 ping 验证端到端可达"]),
    ("ospf", ["router ospf 1 并手动设置 router-id",
              "用 network 或接口下 ip ospf 宣告网段",
              "show ip ospf neighbor 确认邻居 FULL",
              "show ip route ospf 检查 O 路由"]),
    ("eigrp", ["router eigrp 并配置 AS 号",
               "network 宣告直连网段、关闭 auto-summary",
               "show ip eigrp neighbors 确认邻居",
               "检查 EIGRP 拓扑表与路由表"]),
    ("nat", ["在边界路由器标注 ip nat inside / outside",
             "按需求配置静态、动态或 PAT 过载",
             "show ip nat translations 验证转换表",
             "由内外网分别发起访问验证"]),
    ("dhcp", ["建立地址池（网络、网关、DNS）",
              "排除保留地址",
              "在客户端网段接口配置 ip helper-address",
              "客户端 ipconfig 或 show ip dhcp binding 验证"]),
    ("acl", ["按需求逐条写 ACL（顺序敏感，先具体后宽泛）",
             "在正确接口与方向应用（in/out）",
             "show access-lists 查看命中计数",
             "用测试流量验证 permit/deny 结果"]),
    ("etherchannel", ["两端选择一致的 channel-group 模式（LACP/PAgP/on）",
                      "确保成员口速率、双工、VLAN 一致",
                      "show etherchannel summary 确认 (SU)",
                      "断开一条链路验证冗余不中断"]),
    ("stp", ["show spanning-tree 观察根桥与端口角色",
             "调整优先级或 cost 控制根桥与阻塞口",
             "确认 PortFast/根保护等增强特性",
             "断开主链路观察收敛与切换"]),
    ("vlan", ["创建 VLAN 并命名",
              "把接入口划入对应 access VLAN",
              "配置 trunk 并限制允许的 VLAN 列表",
              "show vlan brief / show interfaces trunk 验证"]),
    ("interface", ["按编址表配置接口 IP 并 no shutdown",
                   "核对速率/双工与描述信息",
                   "show ip interface brief 确认状态",
                   "同网段互 ping 验证"]),
]


def domain_of(folder):
    low = folder.lower()
    for dom, keys in DOMAIN_RULES:
        for k in keys:
            if k in low:
                return dom
    return "Network Fundamentals"


def tasks_of(title):
    low = title.lower()
    for key, tasks in TASKS:
        if key in low:
            return tasks
    return ["打开 .pkt 阅读拓扑、编址表与题目要求",
            "按顺序逐台设备完成配置",
            "用 show 命令自检每条配置",
            "ping / traceroute 做端到端验证"]


VTT_TIME = re.compile(r"^\d{2}:\d{2}:\d{2}\.\d{3} --> .*$")


def vtt_hint(path):
    if not os.path.exists(path):
        return ""
    lines = []
    with io.open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if (not line or VTT_TIME.match(line) or line.startswith("WEBVTT")
                    or line.startswith("NOTE") or line.startswith("Kind:")
                    or line.startswith("Language:")):
                continue
            if line not in lines[-3:]:
                lines.append(line)
            if len(" ".join(lines)) > 700:
                break
    return " ".join(lines)[:700]


def main():
    root = sys.argv[1]
    labdir = os.path.join(root, "assets", "labs", "ccna")
    os.makedirs(labdir, exist_ok=True)
    out = []
    copied = 0
    for folder in sorted(d for d in os.listdir(COURSE) if os.path.isdir(os.path.join(COURSE, d))):
        fdir = os.path.join(COURSE, folder)
        dom = domain_of(folder)
        files = sorted(os.listdir(fdir))
        for fn in files:
            if not fn.lower().endswith(".pkt"):
                continue
            src = os.path.join(fdir, fn)
            # 保持目录层级信息，避免同名覆盖
            day = folder.split(" - ")[0].strip()
            slug = re.sub(r"[^A-Za-z0-9]+", "-", fn[:-4]).strip("-").lower()
            dst_name = "%s-%s.pkt" % (re.sub(r"[^0-9]+", "", day) or "x", slug)
            dst = os.path.join(labdir, dst_name)
            shutil.copyfile(src, dst)
            copied += 1
            title = re.sub(r"^Day \d+\s*", "", re.sub(r"^\d+\.\s*", "", fn[:-4])).strip()
            hint = ""
            # 同目录下匹配讲解字幕：3. Lab Configuring Static Routes.vtt
            for v in files:
                if not v.lower().endswith(".vtt"):
                    continue
                vn = v.lower()
                if "lab" in vn and "slides" not in vn:
                    hint = vtt_hint(os.path.join(fdir, v))
                    break
            tasks = tasks_of(title)
            out.append({
                "id": "ccna-lab-%d" % len(out),
                "conceptId": "concept-lab-%s" % (slug[:36] or "ccna"),
                "concept": "%s · %s" % (day, title),
                "domain": dom,
                "difficulty": "hard",
                "source": "udemy-ccna-2025-pkt",
                "tags": ["ccna", "200-301", "lab", "packet-tracer"],
                "type": "lab",
                "variants": [{
                    "text": "实验：%s（%s）。下载下面的 .pkt 文件，在 Cisco Packet Tracer 中完成下列任务，完成后按自评记录。" % (title, day),
                    "options": [],
                    "answer": "done",
                    "explanation": (hint + "\n\n自检要点：" if hint else "自检要点：") + "；".join(tasks),
                    "labFile": "assets/labs/ccna/" + dst_name,
                    "labTasks": tasks,
                    "labSource": fn,
                }],
            })
    dst = os.path.join(root, "questions", "generated", "ccna-lab-pool.json")
    payload = {
        "_meta": {
            "title": "CCNA 200-301 Packet Tracer 实验（Udemy 2025-3）",
            "syllabusVersion": "CCNA-200301-lab-v1",
            "generatedAt": "2026-12-07",
            "questionCount": len(out),
            "sourceNote": "lab 题为自评型：打开 .pkt 完成配置任务，再由学员自评完成与否，讲解字幕作为提示。",
        },
        "questions": out,
    }
    with io.open(dst, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    print("复制 pkt", copied, "生成 lab 题", len(out), "->", dst)


if __name__ == "__main__":
    main()
