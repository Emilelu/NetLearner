# -*- coding: utf-8 -*-
"""把 Examtopics 公开题集里的 Drag and Drop 条目（153 条）
转成 NetLearner 的 match（配对）题。

dump()['drag_drop_data'] 结构：
  sources: [可拖拽项 ...]
  targets: [{id, label, expected}]

两种形态：
  A 一对一：每个 target 的 expected 各不相同 -> left=expected, right=label
  B 归桶：多个 target 的 expected 相同 -> left=label, right=去重后的桶, answer=桶下标
"""
import io
import json
import os
import re
import sys
import base64
import hashlib

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.join(os.path.dirname(ROOT), 'NetLearner')
IMG_DIR = os.path.join(REPO, 'questions', 'images', 'ccna-dnd')
OUT = os.path.join(REPO, 'questions', 'generated', 'ccna-dnd-match.json')


def norm(s):
    s = (s or '').strip()
    s = s.replace('\u2019', "'").replace('\u2013', '-').replace('\u00a0', ' ')
    return re.sub(r'\s+', ' ', s)


def clean_html(s):
    s = re.sub(r'<br\s*/?>', ' ', s or '')
    s = re.sub(r'<[^>]+>', ' ', s)
    s = s.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<')
    s = s.replace('&gt;', '>').replace('&quot;', '"')
    return norm(s)


def domain_of(topic, prompt):
    t = (topic or '') + ' ' + (prompt or '')
    t = t.lower()
    rules = [
        ('Automation', ['automation', 'ansible', 'puppet', 'chef', 'rest api', 'json', 'sdn', 'controller-based', 'terraform']),
        ('Security Fundamentals', ['security', 'aaa', 'acl', 'vpn', 'port security', 'dhcp snooping', 'arp inspection', 'threat', 'attack', 'wpa', '802.1x', 'radius', 'tacacs']),
        ('IP Services', ['nat', 'dhcp', 'dns', 'ntp', 'snmp', 'syslog', 'qos', 'hsrp', 'vrrp', 'fhrp', 'ssh', 'tftp', 'ftp']),
        ('IP Connectivity', ['ospf', 'eigrp', 'static route', 'routing', 'route', 'bgp', 'subnet', 'gateway', 'ipv6']),
        ('Network Access', ['vlan', 'trunk', 'spanning', 'stp', 'etherchannel', 'wlan', 'wireless', 'access point', 'switch', 'port']),
        ('Network Fundamentals', ['osi', 'tcp', 'udp', 'ethernet', 'topology', 'cable', 'layer', 'mac address', 'ipv4', 'ipv6 address']),
    ]
    for dom, keys in rules:
        for k in keys:
            if k in t:
                return dom
    return 'Network Fundamentals'


def save_image(duri, qid):
    if not duri or not duri.startswith('data:image'):
        return None
    head, b64 = duri.split(',', 1)
    m = re.match(r'data:image/(\w+)', head)
    ext = {'jpeg': 'jpg', 'jpg': 'jpg', 'png': 'png', 'gif': 'gif'}.get(m.group(1), 'jpg')
    if not os.path.isdir(IMG_DIR):
        os.makedirs(IMG_DIR)
    data = base64.b64decode(b64)
    sha = hashlib.sha1(data).hexdigest()[:16]
    rel = 'questions/images/ccna-dnd/%s.%s' % (sha, ext)
    path = os.path.join(REPO, rel.replace('/', os.sep))
    if not os.path.exists(path):
        io.open(path, 'wb').write(data)
    return rel


def build():
    items = []
    skipped = []
    for name in sorted(os.listdir(ROOT)):
        if not re.match(r'^b\d+\.json$', name):
            continue
        data = json.load(io.open(os.path.join(ROOT, name), encoding='utf-8'))
        qs = data if isinstance(data, list) else data.get('questions', data)
        for q in qs:
            if (q.get('type') or '') != 'Drag and Drop':
                continue
            dd = q.get('drag_drop_data') or {}
            targets = dd.get('targets') or []
            if not targets:
                skipped.append((q.get('qid'), 'no targets'))
                continue
            labels = [clean_html(t.get('label')) for t in targets]
            expected = [clean_html(t.get('expected')) for t in targets]
            if any(not e for e in expected):
                skipped.append((q.get('qid'), 'empty expected'))
                continue

            uniq_exp = []
            for e in expected:
                if e not in uniq_exp:
                    uniq_exp.append(e)

            if len(uniq_exp) == len(expected):
                left = expected
                right = labels
                ans = list(range(len(left)))
            else:
                left = labels
                right = uniq_exp
                ans = [uniq_exp.index(e) for e in expected]

            prompt = clean_html(q.get('prompt')).replace('DRAG DROP - ', '')
            prompt = re.sub(r'\s*Select and Place:?\s*$', '', prompt, flags=re.I)
            img = save_image(q.get('image'), q.get('qid'))
            expl = clean_html(q.get('explanation'))
            if expl.lower() in ('refer to solution diagram', 'none', ''):
                expl = ''
            items.append({
                'id': 'ccna-dnd-%s' % q.get('qid'),
                'conceptId': 'ccna-200-301-dnd',
                'concept': 'Drag and Drop · 配对题',
                'domain': domain_of(q.get('topic'), q.get('prompt')),
                'difficulty': 2,
                'source': 'examtopics-dump-dnd',
                'tags': ['drag-and-drop', 'drag'],
                'type': 'match',
                'variants': [{
                    'text': prompt,
                    'leftItems': left,
                    'rightItems': right,
                    'answer': ','.join(str(a) for a in ans),
                    'explanation': expl,
                    **({'image': img} if img else {}),
                }],
            })
    return items, skipped


def main():
    items, skipped = build()
    n_match = len(items)
    pool = {
        '_meta': {
            'version': 1,
            'syllabusVersion': 'CCNA-200301-dnd-v1',
            'source': 'Examtopics 200-301 公开题集（Drag and Drop 条目，含结构化 target/expected）',
            'count': n_match,
            'note': '配对题由 drag_drop_data 转换：一对一形态用 expected→label，归桶形态用 label→去重桶',
        },
        'meta': {'id': 'ccna-dnd-match', 'title': 'CCNA 拖拽/配对题', 'target': 'CCNA'},
        'questions': items,
    }
    io.open(OUT, 'w', encoding='utf-8').write(json.dumps(pool, ensure_ascii=False, indent=1))
    types = {}
    for it in items:
        v = it['variants'][0]
        dup = len(v['leftItems']) != len(set(v['leftItems']))
        types['bucketed' if dup else 'one2one'] = types.get('bucketed' if dup else 'one2one', 0) + 1
    print('written', OUT)
    print('match questions', n_match, types, 'skipped', len(skipped), skipped[:5])
    print('with image', sum(1 for it in items if it['variants'][0].get('image')))


if __name__ == '__main__':
    main()
