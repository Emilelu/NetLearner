#!/usr/bin/env node
/**
 * 实验题配置校验自检。
 *
 * 1. 每个 lab 至少 2 条校验项，且正则都能编译；
 * 2. 对代表性实验喂一段「正确」的 show running-config，要求全部通过；
 * 3. 喂一段「错误」配置，要求至少一条不通过（避免正则写得太松，什么都能过）。
 *
 * 用法：node scripts/verify-lab-checks.js [lab-pool.json]
 */
'use strict';

const fs = require('fs');
const path = require('path');

const poolPath = process.argv[2] || path.join(__dirname, '..', 'questions', 'generated', 'ccna-lab-pool.json');
const pool = JSON.parse(fs.readFileSync(poolPath, 'utf8'));
const labs = (pool.questions || []).filter((q) => q.type === 'lab');

let failed = 0;
const fail = (msg) => {
  failed += 1;
  console.log('  FAIL ' + msg);
};

// ---- 1. 结构与正则合法性 ----
let totalChecks = 0;
for (const q of labs) {
  const v = (q.variants && q.variants[0]) || {};
  const checks = v.labChecks || [];
  totalChecks += checks.length;
  if (checks.length < 2) fail(`${q.id} 校验项不足 2 条（${checks.length}）`);
  for (const c of checks) {
    if (!c.label || !c.pattern) fail(`${q.id} 校验项缺 label/pattern`);
    try {
      new RegExp(c.pattern, 'i');
    } catch (e) {
      fail(`${q.id} 正则无法编译：${c.pattern}（${e.message}）`);
    }
  }
}
console.log(`题库：${labs.length} 个实验，${totalChecks} 条校验项`);

// ---- 2/3. 代表性夹具 ----
const FIXTURES = [
  { key: 'gre tunnel', good: `interface Tunnel0
 ip address 10.0.0.1 255.255.255.252
 tunnel source GigabitEthernet0/0
 tunnel destination 203.0.113.2` },
  { key: 'hsrp', good: `interface GigabitEthernet0/1
 ip address 10.0.0.2 255.255.255.0
 standby 1 ip 10.0.0.254
 standby 1 priority 110
 standby 1 preempt` },
  { key: 'stp & hsrp', good: `spanning-tree vlan 10 priority 24576
interface Vlan10
 ip address 10.0.0.2 255.255.255.0
 standby 10 ip 10.0.0.254
 standby 10 preempt` },
  { key: 'dtp & vtp', good: `vlan 10
 vlan 20
interface GigabitEthernet0/1
 switchport mode trunk
 switchport nonegotiate
vtp mode server` },
  { key: 'ntp', good: `ntp authenticate
ntp authentication-key 1 md5 cisco
ntp trusted-key 1
ntp server 1.1.1.1
clock timezone CST 8` },
  { key: 'ssh', good: `ip domain name lab.local
username admin privilege 15 secret cisco
crypto key generate rsa modulus 1024
ip ssh version 2
line vty 0 4
 transport input ssh
 login local` },
  { key: 'port security', good: `interface GigabitEthernet0/1
 switchport mode access
 switchport port-security
 switchport port-security maximum 2
 switchport port-security violation shutdown` },
  { key: 'qos', good: `mls qos
class-map match-all VOICE
 match dscp ef
policy-map WAN
 class VOICE
  priority percent 30
interface GigabitEthernet0/0
 service-policy output WAN` },
  { key: 'dynamic arp inspection', good: `ip dhcp snooping
ip dhcp snooping vlan 10
ip arp inspection vlan 10
interface GigabitEthernet0/1
 ip arp inspection trust` },
  { key: 'dhcp snooping', good: `ip dhcp snooping
ip dhcp snooping vlan 10
interface GigabitEthernet0/1
 ip dhcp snooping trust` },
  { key: 'ipv6 configuration', good: `ipv6 unicast-routing
interface GigabitEthernet0/0
 ipv6 address 2001:DB8:1::1/64
 ipv6 address 2001:DB8:1::2/64 eui-64` },
  { key: 'ipv6 static', good: `ipv6 unicast-routing
ipv6 route ::/0 2001:DB8:1::1
interface GigabitEthernet0/1
 ipv6 address 2001:DB8:2::2/64` },
  { key: 'snmp', good: `snmp-server community cisco RO
snmp-server host 10.0.0.5 version 2c cisco
snmp-server enable traps` },
  { key: 'syslog', good: `service timestamps log datetime msec
logging host 10.0.0.5
logging trap informational
logging buffered 8192` },
  { key: 'dns', good: `ip name-server 8.8.8.8
ip domain name lab.local
ip domain lookup
ip host server1 10.0.0.10` },
  { key: 'ftp & tftp', good: `ip ftp username cisco
ip ftp password cisco
ip tftp source-interface GigabitEthernet0/1
interface GigabitEthernet0/1
 no shutdown` },
  { key: 'cdp & lldp', good: `cdp timer 30
lldp run
interface GigabitEthernet0/1
 lldp transmit
 lldp receive` },
  { key: 'standard acl', good: `access-list 1 permit 10.0.0.0 0.0.0.255
interface GigabitEthernet0/1
 ip access-group 1 in` },
  { key: 'extended acl', good: `access-list 100 permit tcp host 10.0.0.1 host 10.0.0.2 eq 80
interface GigabitEthernet0/1
 ip access-group 100 in` },
  { key: 'static nat', good: `interface GigabitEthernet0/0
 ip nat inside
interface GigabitEthernet0/1
 ip nat outside
ip nat inside source static 10.0.0.10 203.0.113.10` },
  { key: 'dynamic nat', good: `ip nat pool PUBLIC 203.0.113.1 203.0.113.254 netmask 255.255.255.0
access-list 1 permit 10.0.0.0 0.0.0.255
ip nat inside source list 1 pool PUBLIC
interface GigabitEthernet0/0
 ip nat inside` },
  { key: 'dhcp', good: `ip dhcp excluded-address 10.0.0.1 10.0.0.10
ip dhcp pool LAN
 network 10.0.0.0 255.255.255.0
 default-router 10.0.0.1
interface GigabitEthernet0/0
 ip helper-address 10.0.0.5` },
  { key: 'floating static', good: `ip route 0.0.0.0 0.0.0.0 10.0.0.1 200
interface GigabitEthernet0/1
 ip address 10.0.0.2 255.255.255.0
 no shutdown` },
  { key: 'static route', good: `ip route 192.168.2.0 255.255.255.0 10.0.0.2
interface GigabitEthernet0/1
 ip address 10.0.0.1 255.255.255.0
 no shutdown` },
  { key: 'ospf', good: `router ospf 1
 router-id 1.1.1.1
 network 10.0.0.0 0.0.0.255 area 0` },
  { key: 'eigrp', good: `router eigrp 100
 network 10.0.0.0 0.0.0.255
 passive-interface GigabitEthernet0/1` },
  { key: 'etherchannel', good: `interface GigabitEthernet0/1
 channel-group 1 mode active
 switchport mode trunk
interface GigabitEthernet0/2
 channel-group 1 mode active
 switchport mode trunk` },
  { key: 'configuring spanning tree', good: `spanning-tree vlan 1 root primary
interface GigabitEthernet0/1
 spanning-tree portfast
 spanning-tree bpduguard enable` },
  { key: 'rapid stp', good: `spanning-tree mode rapid-pvst
interface GigabitEthernet0/1
 spanning-tree portfast
 spanning-tree link-type point-to-point` },
  { key: 'analyzing stp', good: `spanning-tree vlan 1 priority 4096
interface GigabitEthernet0/1
 no shutdown` },
  { key: 'vlan', good: `vlan 10
 name SALES
interface GigabitEthernet0/1
 switchport access vlan 10
interface GigabitEthernet0/2
 switchport mode trunk` },
  { key: 'voice vlan', good: `interface GigabitEthernet0/1
 switchport mode access
 switchport access vlan 10
 switchport voice vlan 20` },
  { key: 'wireless lans', good: `interface Dot11Radio0
 ssid CORP-WIFI
 ip address 10.0.0.2 255.255.255.0
 no shutdown` },
  { key: 'basic device security', good: `hostname R1
enable secret cisco
service password-encryption
username admin secret cisco
banner motd ^Authorized only^
line con 0
 password cisco
 login` },
  { key: 'ethernet lan switching', good: `interface GigabitEthernet0/1
 switchport mode access
 speed 100
 duplex full
 no shutdown` },
  { key: 'ipv4 addresses', good: `interface GigabitEthernet0/1
 description to-R2
 ip address 192.168.1.1 255.255.255.0
 no shutdown` },
  { key: 'vlsm', good: `interface GigabitEthernet0/1
 ip address 10.0.0.1 255.255.255.252
 no shutdown
ip route 0.0.0.0 0.0.0.0 10.0.0.2` },
  { key: 'interface', good: `interface GigabitEthernet0/1
 description to-SW1
 ip address 10.0.0.1 255.255.255.0
 no shutdown` },
  { key: 'packet tracer introduction', good: `hostname R1
interface GigabitEthernet0/0
 ip address 192.168.1.1 255.255.255.0
 no shutdown` },
  { key: 'life of a packet', good: `hostname R1
interface GigabitEthernet0/1
 ip address 10.0.0.1 255.255.255.0
 no shutdown` },
];

const matcher = (checks, cfg) =>
  checks.map((c) => ({ label: c.label, ok: new RegExp(c.pattern, 'i').test(cfg) }));

for (const fx of FIXTURES) {
  const lab = labs.find((q) => String(q.concept || '').toLowerCase().includes(fx.key));
  if (!lab) {
    fail(`夹具找不到对应实验：${fx.key}`);
    continue;
  }
  const checks = lab.variants[0].labChecks || [];

  const goodRes = matcher(checks, fx.good);
  const badOnes = goodRes.filter((r) => !r.ok);
  if (badOnes.length) {
    fail(`${lab.id}（${fx.key}）正确配置未通过：${badOnes.map((r) => r.label).join(' / ')}`);
  }

  const badRes = matcher(checks, 'hostname X\ninterface Gi0/1\n no shutdown');
  if (badRes.every((r) => r.ok)) {
    fail(`${lab.id}（${fx.key}）校验过松：空配置也全过`);
  }
  if (!badOnes.length && badRes.some((r) => !r.ok)) {
    console.log(`  ok   ${lab.id} ${fx.key}：好配置 3/3 通过，坏配置被拦`);
  }
}

console.log(failed ? `\n${failed} 项失败` : '\n全部通过');
process.exit(failed ? 1 : 0);
