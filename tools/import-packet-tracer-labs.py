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


# 关键配置命令校验：把 show running-config 粘回来，逐条正则匹配
CHECKS = [
    # ---- 具体主题（顺序敏感：更具体的放前面）----
    (("stp & hsrp",), [
        {"label": "调整了 STP 根桥（root primary/secondary 或 priority）", "pattern": r"spanning-tree vlan \d+ (root|priority)"},
        {"label": "配置了 HSRP 虚拟 IP", "pattern": r"standby \d+ ip \d"},
        {"label": "配置了 HSRP 抢占", "pattern": r"standby \d+ preempt"},
    ], ""),
    (("floating static",), [
        {"label": "写了带管理距离的浮动静态路由", "pattern": r"ip route \d+\S* \d+\S* \S+ \d+"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
        {"label": "接口配置了 ip address", "pattern": r"ip address \d"},
    ], ""),
    (("ipv6 static",), [
        {"label": "启用 ipv6 unicast-routing", "pattern": r"ipv6 unicast-routing"},
        {"label": "写了 ipv6 route 静态路由", "pattern": r"ipv6 route \S+"},
        {"label": "接口配置了 IPv6 地址", "pattern": r"ipv6 address [0-9a-f:]+/\d+"},
    ], ""),
    (("static route",), [
        {"label": "有 ip route 静态路由条目", "pattern": r"ip route \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
        {"label": "接口配置了 ip address", "pattern": r"ip address \d"},
    ], ""),
    (("configuring spanning tree", "configuring spanning-tree"), [
        {"label": "指定了根桥（root primary/secondary）", "pattern": r"spanning-tree vlan \d+ (root (primary|secondary)|priority \d+)"},
        {"label": "配置了 PortFast（接入口）", "pattern": r"spanning-tree portfast"},
        {"label": "配置了 BPDU Guard 或优先级", "pattern": r"bpduguard|spanning-tree vlan \d+ priority"},
    ], ""),
    (("rapid stp",), [
        {"label": "切换到 rapid-pvst 模式", "pattern": r"spanning-tree mode rapid-pvst"},
        {"label": "接入口配置了 PortFast", "pattern": r"spanning-tree portfast"},
        {"label": "trunk 口指定 link-type", "pattern": r"spanning-tree link-type point-to-point"},
    ], ""),
    (("analyzing stp",), [
        {"label": "调整了 spanning-tree 参数", "pattern": r"spanning-tree"},
        {"label": "指定了根桥或优先级", "pattern": r"root (primary|secondary)|priority \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
    ], ""),
    (("etherchannel",), [
        {"label": "成员口加入 channel-group", "pattern": r"channel-group"},
        {"label": "两端模式一致（LACP/PAgP/on）", "pattern": r"channel-group \d+ mode (active|passive|desirable|auto|on)"},
        {"label": "成员口 switchport 配置一致", "pattern": r"switchport (mode|access vlan|trunk)"},
    ], ""),
    (("dtp & vtp",), [
        {"label": "交换机端口设为 trunk", "pattern": r"switchport mode trunk"},
        {"label": "关闭 DTP 协商", "pattern": r"switchport nonegotiate"},
        {"label": "配置了 VTP 角色", "pattern": r"vtp mode (server|client|transparent)|vtp (server|client|transparent)"},
    ], ""),
    (("voice vlan",), [
        {"label": "接入口划入数据 VLAN", "pattern": r"switchport access vlan \d+"},
        {"label": "配置了 voice VLAN", "pattern": r"switchport voice vlan \d+"},
        {"label": "端口为 access 模式", "pattern": r"switchport mode access"},
    ], ""),
    (("vlan",), [
        {"label": "创建了 VLAN", "pattern": r"vlan \d+"},
        {"label": "接入口划入 VLAN", "pattern": r"switchport access vlan \d+"},
        {"label": "配置了 trunk", "pattern": r"switchport mode trunk"},
    ], ""),
    (("hsrp",), [
        {"label": "配置了 HSRP 虚拟 IP", "pattern": r"standby \d+ ip \d"},
        {"label": "调整了优先级", "pattern": r"standby \d+ priority \d"},
        {"label": "配置了抢占或接口跟踪", "pattern": r"standby \d+ (preempt|track)"},
    ], ""),
    (("ipv6 configuration",), [
        {"label": "启用 ipv6 unicast-routing", "pattern": r"ipv6 unicast-routing"},
        {"label": "接口配置了 IPv6 地址", "pattern": r"ipv6 address [0-9a-f:]+/\d+"},
        {"label": "配置了 link-local / eui-64 / autoconfig 之一", "pattern": r"eui-64|ipv6 address (autoconfig|dhcp)|ipv6 enable"},
    ], ""),
    (("cdp & lldp",), [
        {"label": "调整了 CDP（timer/holdtime 或 run）", "pattern": r"cdp (timer|holdtime|run)"},
        {"label": "启用了 LLDP", "pattern": r"lldp run"},
        {"label": "配置了 LLDP 收发", "pattern": r"lldp (transmit|receive)"},
    ], ""),
    (("ntp",), [
        {"label": "指定了 ntp server", "pattern": r"ntp server \S+"},
        {"label": "配置了 ntp master 或认证", "pattern": r"ntp master|ntp authenticate|ntp trusted-key"},
        {"label": "设置了时区/时钟", "pattern": r"clock timezone|clock set"},
    ], ""),
    (("dns",), [
        {"label": "指定了 ip name-server", "pattern": r"ip name-server"},
        {"label": "配置了域名或域名解析开关", "pattern": r"ip domain (name|lookup)"},
        {"label": "写了静态主机条目", "pattern": r"ip host \S+"},
    ], ""),
    (("snmp",), [
        {"label": "配置了 community 字符串", "pattern": r"snmp-server community \S+"},
        {"label": "指定了 SNMP 管理端", "pattern": r"snmp-server host"},
        {"label": "开启了 trap 或 location/contact", "pattern": r"snmp-server (enable traps|location|contact)"},
    ], ""),
    (("syslog",), [
        {"label": "指定了日志服务器", "pattern": r"logging host"},
        {"label": "设置了日志级别", "pattern": r"logging trap \S+|logging buffered"},
        {"label": "给日志加了时间戳", "pattern": r"service timestamps log datetime"},
    ], ""),
    (("ssh",), [
        {"label": "配置了域名（生成密钥的前提）", "pattern": r"ip domain (name|-name)"},
        {"label": "生成了 RSA 密钥", "pattern": r"crypto key|ip ssh (version|time-out|authentication-retries)"},
        {"label": "vty 只允许 SSH 并启用本地认证", "pattern": r"transport input ssh|login local"},
    ], ""),
    (("ftp & tftp",), [
        {"label": "配置了 FTP 账号", "pattern": r"ip ftp (username|password)"},
        {"label": "指定了 TFTP 源接口或 ·archive· 备份", "pattern": r"ip tftp source-interface|archive|path"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
    ], ""),
    (("dhcp snooping",), [
        {"label": "启用了 DHCP snooping", "pattern": r"ip dhcp snooping"},
        {"label": "指定了信任端口", "pattern": r"ip dhcp snooping trust"},
        {"label": "限定了生效 VLAN", "pattern": r"ip dhcp snooping vlan \d+"},
    ], ""),
    (("dynamic arp inspection",), [
        {"label": "在 VLAN 上启用 DAI", "pattern": r"ip arp inspection vlan \d+"},
        {"label": "指定了信任端口", "pattern": r"ip arp inspection trust"},
        {"label": "DHCP snooping 同时开启（DAI 的前提）", "pattern": r"ip dhcp snooping"},
    ], ""),
    (("port security",), [
        {"label": "端口启用了 port-security", "pattern": r"switchport port-security"},
        {"label": "限制了 MAC 数量或启用 sticky", "pattern": r"switchport port-security (maximum|mac-address sticky)"},
        {"label": "设置了违规动作", "pattern": r"switchport port-security violation (protect|restrict|shutdown)"},
    ], ""),
    (("qos",), [
        {"label": "全局启用了 mls qos", "pattern": r"mls qos"},
        {"label": "定义了 class-map / policy-map", "pattern": r"(class-map|policy-map) \S+"},
        {"label": "把策略挂到接口并分配带宽", "pattern": r"service-policy (input|output)|(priority|bandwidth) \d+"},
    ], ""),
    (("gre tunnel",), [
        {"label": "创建了 Tunnel 接口", "pattern": r"interface Tunnel\d+"},
        {"label": "指定了 tunnel source / destination", "pattern": r"tunnel (source|destination) \S+"},
        {"label": "给 Tunnel 配了 IP 地址", "pattern": r"ip address \d"},
    ], ""),
    (("wireless lans",), [
        {"label": "配置了 SSID", "pattern": r"ssid \S+"},
        {"label": "配置了无线接口/管理地址", "pattern": r"interface Dot11Radio\d|ip address \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
    ], ""),
    (("ospf",), [
        {"label": "启用 router ospf 进程", "pattern": r"router ospf"},
        {"label": "用 network 或接口 ip ospf 宣告网段", "pattern": r"network \d|ip ospf \d"},
        {"label": "设置了 router-id", "pattern": r"router-id"},
    ], ""),
    (("eigrp",), [
        {"label": "启用 router eigrp 并带 AS 号", "pattern": r"router eigrp"},
        {"label": "用 network 宣告网段", "pattern": r"network \d"},
        {"label": "关闭 auto-summary", "pattern": r"no auto-summary|passive-interface|eigrp router-id|variance"},
    ], ""),
    (("standard acl",), [
        {"label": "写了标准 ACL（access-list 1-99 或 ip access-list standard）", "pattern": r"access-list \d{1,2} |ip access-list standard"},
        {"label": "在接口/线路上应用了 ACL", "pattern": r"ip access-group|access-class"},
        {"label": "ACL 里有 permit/deny 具体网段", "pattern": r"(permit|deny) \d"},
    ], ""),
    (("extended acl",), [
        {"label": "写了扩展 ACL（access-list 100-199）", "pattern": r"access-list 1\d\d |ip access-list extended"},
        {"label": "指定了协议与端口", "pattern": r"(tcp|udp|icmp|ip) \S+ .*(eq|gt|lt)"},
        {"label": "在接口上应用了 ACL", "pattern": r"ip access-group"},
    ], ""),
    (("acl",), [
        {"label": "写了 ACL 条目", "pattern": r"access-list|ip access-list"},
        {"label": "在接口/线路下应用了 ACL", "pattern": r"ip access-group|access-class"},
        {"label": "ACL 里有 permit/deny 具体网段", "pattern": r"(permit|deny) \d"},
    ], ""),
    (("static nat",), [
        {"label": "配置了静态 NAT 映射", "pattern": r"ip nat inside source static"},
        {"label": "接口标注 ip nat inside", "pattern": r"ip nat inside"},
        {"label": "接口标注 ip nat outside", "pattern": r"ip nat outside"},
    ], ""),
    (("dynamic nat",), [
        {"label": "配置了 NAT 地址池或用接口过载", "pattern": r"ip nat pool|ip nat inside source list"},
        {"label": "写了匹配的 ACL", "pattern": r"access-list \d+"},
        {"label": "接口标注了 inside / outside", "pattern": r"ip nat inside|ip nat outside"},
    ], ""),
    (("nat",), [
        {"label": "接口标注 ip nat inside", "pattern": r"ip nat inside"},
        {"label": "接口标注 ip nat outside", "pattern": r"ip nat outside"},
        {"label": "配置了 NAT 规则（source list / static）", "pattern": r"ip nat (inside )?source"},
    ], ""),
    (("dhcp",), [
        {"label": "建立了 ip dhcp pool", "pattern": r"ip dhcp pool"},
        {"label": "地址池有 network 与 default-router", "pattern": r"default-router"},
        {"label": "配置了 ip helper-address 或排除了保留地址", "pattern": r"ip helper-address|excluded-address"},
    ], ""),
    (("vlsm",), [
        {"label": "接口配置了 ip address", "pattern": r"ip address \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
        {"label": "写了路由（静态或动态）", "pattern": r"ip route|router (ospf|eigrp)"},
    ], ""),
    (("basic device security",), [
        {"label": "设置了 enable secret / password", "pattern": r"enable (secret|password)"},
        {"label": "开启 service password-encryption", "pattern": r"service password-encryption"},
        {"label": "配置了登录账号或 console 密码", "pattern": r"username \S+|line con"},
    ], ""),
    (("ethernet lan switching",), [
        {"label": "端口设为 access", "pattern": r"switchport mode access"},
        {"label": "调整了 speed / duplex", "pattern": r"(speed|duplex) (auto|\d+|full|half)"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
    ], ""),
    (("ipv4 addresses",), [
        {"label": "接口配置了 ip address", "pattern": r"ip address \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
        {"label": "写了 description 便于核对", "pattern": r"description \S"},
    ], ""),
    (("interface",), [
        {"label": "配置了接口 IP", "pattern": r"ip address \d"},
        {"label": "接口 no shutdown", "pattern": r"no shutdown"},
        {"label": "写了 description（便于核对）", "pattern": r"description \S"},
    ], ""),
    # ---- 以观察为主的实验：只校验设备命名与接口是否已配 ----
    (("packet tracer introduction", "connecting devices", "osi model", "life of a packet"), [
        {"label": "设备已命名（hostname）", "pattern": r"hostname \S+"},
        {"label": "至少一个接口配了 ip address", "pattern": r"ip address \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
    ], "本实验以观察/验证为主，校验只核对设备命名与接口地址是否已配置。"),
]

OBSERVATION_NOTE = "本实验以观察/验证为主，校验只核对设备命名与接口地址是否已配置。"


def checks_of(title):
    t = (title or '').lower()
    for keys, items, note in CHECKS:
        for key in keys:
            if key in t:
                return items, (note or None)
    # 兜底：任何实验都至少有结构性校验，不再退化成纯自评
    return [
        {"label": "设备已命名（hostname）", "pattern": r"hostname \S+"},
        {"label": "接口配置了 ip address", "pattern": r"ip address \d"},
        {"label": "接口已 no shutdown", "pattern": r"no shutdown"},
    ], "未匹配到该实验的专属配置项，暂用通用校验（设备命名 + 接口地址 + 接口启用）。"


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
            checks, check_note = checks_of(title)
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
                    "labChecks": checks,
                    "labCheckNote": check_note,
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
