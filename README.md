# Enterprise Campus Layer 2 Security Hardening (DHCP Snooping, DAI, Port Security & Isolation)

![Architecture](https://img.shields.io/badge/Architecture-Zero--Trust%20Campus%20Access%20Layer-0284c7?style=flat-square)
![Anti-Spoofing](https://img.shields.io/badge/Anti--Spoofing-DHCP%20Snooping%20%2B%20DAI%2FIPSG-0ea5e9?style=flat-square)
![MAC Control](https://img.shields.io/badge/Endpoint%20Control-Sticky%20Port%20Security%20%2B%20Protected%20Ports-6366f1?style=flat-square)
![Multi-Vendor](https://img.shields.io/badge/Multi--Vendor-Cisco%20IOS%20%7C%20Huawei%20VRP-f97316?style=flat-square)
![Automation](https://img.shields.io/badge/Automation-Python%20Zero--Touch%20API-22c55e?style=flat-square)

---

## 1. Executive Business Case & Architectural Overview

An unhardened Layer 2 campus access switch is vulnerable to four classic insider and physical-port attack vectors: **Rogue DHCP Server MITM**, **ARP Cache Poisoning / IP Spoofing**, **CAM Table Overflow / Unauthorized Switch Daisy-Chaining**, and **Lateral East–West Endpoint Reconnaissance**.

This project designs, automates, and validates a **defense-in-depth Layer 2 Access Security Stack** across access switch `S1` and core gateway/DHCP switch `S3` (`VLAN 10: 172.16.10.0/24`):

1. **Rogue DHCP Prevention & Binding Authority via DHCP Snooping (`S1`):**
   - Classifies uplink `Ethernet0/3` (toward authoritative DHCP server `S3`) as **Trusted** while keeping all edge user ports (`Ethernet0/1`, `Ethernet0/2`) **Untrusted** — dropping rogue DHCP `OFFER`/`ACK` frames and recording authenticated `[MAC ↔ IP ↔ VLAN ↔ Port]` bindings (`172.16.10.1` for `R1`, `172.16.10.2` for `R2`).
2. **Anti-IP/ARP Spoofing via Dynamic ARP Inspection & IP Source Guard (`DAI / IPSG`):**
   - Validates every ingress packet on untrusted access ports against the **DHCP Snooping Binding Database**, immediately dropping unauthorized static IP spoofing attempts unless explicitly whitelisted via static source bindings.
3. **Hardware MAC Locking via Sticky Port Security (`S1 Ethernet0/2`):**
   - Enforces `maximum 1` MAC address with `sticky` NVRAM persistence and `restrict` violation handling (silently dropping rogue frames and incrementing violation counters without err-disabling the port).
4. **East–West Lateral Isolation + L3 Gateway Inspection (`Protected Ports` + `Local Proxy ARP`):**
   - Blocks direct Layer 2 frame switching between `R1` (`Et0/1`) and `R2` (`Et0/2`) using `switchport protected` (`port-isolate`), while enabling **Intra-VLAN Proxy ARP (`ip local-proxy-arp`)** on `S3` (`Vlan10: 172.16.10.254/24`) so legitimate inter-host traffic must traverse the Layer 3 core for ACL/firewall visibility.

---

## 2. Network Topology (GNS3 Production Design)

![Enterprise Campus L2 Security Hardening Topology](docs/topology.png)

---

## 3. Defense-in-Depth Control & Data-Plane Flow

```mermaid
sequenceDiagram
    autonumber
    participant R1 as R1 (Endpoint 1)<br/>MAC: aabb.cc00.0a00
    participant S1 as S1 (Access Security Switch)<br/>Snooping + DAI + Protected
    participant S3 as S3 (Core Gateway & DHCP)<br/>Vlan10: 172.16.10.254<br/>MAC: aabb.cc80.0800
    participant R2 as R2 (Endpoint 2)<br/>MAC: aabb.cc00.0b00 (Sticky)

    Note over R1,S3: Phase 1: Authenticated DHCP Lease & Binding Table Creation
    R1->>S1: DHCP DISCOVER (Untrusted Et0/1)
    S1->>S3: Forward on Trusted Trunk Et0/3 (Option 82 suppressed)
    S3->>S1: DHCP OFFER / ACK: 172.16.10.1 (Matched Client-ID 01aa.bbcc.000a.00)
    Note over S1: Populate Snooping DB: aabb.cc00.0a00 <-> 172.16.10.1 (VLAN 10, Et0/1)

    Note over R1,R2: Phase 2: DAI Validation + Protected Port L2 Isolation + L3 Proxy ARP
    R1->>S1: ARP Request: Who has 172.16.10.2? (Sender 172.16.10.1 / aabb.cc00.0a00)
    Note over S1: DAI Checks Snooping DB -> VALID! Protected Port Blocks Et0/1 -> Et0/2 Flood!
    S1->>S3: Forward ARP Request to Unprotected Uplink Et0/3
    S3->>R1: Local Proxy ARP Reply: 172.16.10.2 is at aabb.cc80.0800 (S3 Vlan10 MAC)
    R1->>S3: ICMP Echo (Dst IP 172.16.10.2, Dst MAC aabb.cc80.0800) -> Routed via S3 to R2
```

---

## 4. Security Feature & Port Policy Matrix

| Device | Port | Huawei VRP Port | Role | Security Controls Applied |
| :--- | :--- | :--- | :--- | :--- |
| **S3** | `Ethernet0/1` | `GE0/0/1` | Downlink Trunk | 802.1Q Trunk (`VLAN 10`) |
| | `Vlan10` | `Vlanif10` | Core Gateway & DHCP | `172.16.10.254/24` + Static DHCP Reservations + `ip local-proxy-arp` |
| **S1** | `Ethernet0/3` | `GE0/0/12` | Uplink Trunk | `ip dhcp snooping trust` + `ip arp inspection trust` |
| | `Ethernet0/1` | `GE0/0/1` | User Access (`R1`) | Untrusted Snooping + DAI/IPSG + `switchport protected` |
| | `Ethernet0/2` | `GE0/0/2` | User Access (`R2`) | Untrusted Snooping + DAI/IPSG + Sticky Port Security (`max 1`, `restrict`) + `switchport protected` |
| **R1** | `Ethernet0/0` | `GE0/0/3` | Authorized Client | DHCP Assigned `172.16.10.1/24` |
| **R2** | `Ethernet0/0` | `GE0/0/4` | Authorized Client | DHCP Assigned `172.16.10.2/24` |

---

## 5. Multi-Vendor Implementation Reference (Cisco IOS ↔ Huawei VRP)

Full configurations are available in [`configs/cisco-ios/`](configs/cisco-ios/) and [`configs/huawei-vrp/`](configs/huawei-vrp/).

| Security Control | Cisco IOS (`Catalyst / IOU L2`) | Huawei VRP (`S-Series`) |
| :--- | :--- | :--- |
| **Enable DHCP Snooping** | `ip dhcp snooping`<br>`ip dhcp snooping vlan 10`<br>`no ip dhcp snooping information option` | `dhcp enable`<br>`dhcp snooping enable ipv4`<br>`interface ...` → `dhcp snooping enable` |
| **Trust Uplink to DHCP** | `ip dhcp snooping trust` | `dhcp snooping trusted` |
| **Dynamic ARP / IP Check** | `ip arp inspection vlan 10` *(+ `ip verify source` on HW ASIC)* | `ip source check user-bind enable` |
| **Static Binding Whitelist** | `ip source binding <mac> vlan 10 <ip> interface Et0/1` | `user-bind static ip-address <ip> mac-address <mac> interface ... vlan 10` |
| **Sticky Port Security** | `switchport port-security`<br>`switchport port-security maximum 1`<br>`switchport port-security mac-address sticky`<br>`switchport port-security violation restrict` | `port-security enable`<br>`port-security max-mac-num 1`<br>`port-security mac-address sticky`<br>`port-security protect-action restrict` |
| **L2 Port Isolation** | `switchport protected` | `port-isolate mode l2` + `port-isolate enable group 1` |
| **Intra-VLAN Proxy ARP** | `ip proxy-arp` + `ip local-proxy-arp` + `no ip redirects` | `arp-proxy inner-sub-vlan-proxy enable` |

---

## 6. Production Validation & Live Verification Evidence

### 6.1 DHCP Snooping Database & Sticky Port Security State (`S1`)
```text
S1# show ip dhcp snooping binding
MacAddress          IpAddress        Lease(sec)  Type           VLAN  Interface
------------------  ---------------  ----------  -------------  ----  --------------------
AA:BB:CC:00:0B:00   172.16.10.2      86285       dhcp-snooping   10    Ethernet0/2
AA:BB:CC:00:0A:00   172.16.10.1      86285       dhcp-snooping   10    Ethernet0/1
Total number of bindings: 2

S1# show port-security interface Ethernet0/2
Port Security              : Enabled
Port Status                : Secure-up
Violation Mode             : Restrict
Maximum MAC Addresses      : 1
Sticky MAC Addresses       : 1
Last Source Address:Vlan   : aabb.cc00.0b00:10
Security Violation Count   : 0
```

### 6.2 Protected Port Isolation + Core Gateway Local Proxy ARP (`R1` ↔ `R2`)
```text
R1# ping 172.16.10.2 repeat 3 timeout 1
Sending 3, 100-byte ICMP Echos to 172.16.10.2, timeout is 1 seconds:
!!!
Success rate is 100 percent (3/3), round-trip min/avg/max = 13/29/44 ms

R1# show ip arp
Protocol  Address          Age (min)  Hardware Addr   Type   Interface
Internet  172.16.10.1             -   aabb.cc00.0a00  ARPA   Ethernet0/0
Internet  172.16.10.2             1   aabb.cc80.0800  ARPA   Ethernet0/0   ! <-- S3 Vlan10 Proxy MAC
Internet  172.16.10.254           1   aabb.cc80.0800  ARPA   Ethernet0/0   ! <-- S3 Vlan10 Gateway MAC
```

---

## 7. Key Engineering Takeaways

1. **DHCP Option 82 Handling on Pure L2 Snooping Switches:** Cisco IOS switches insert **DHCP Option 82** with `giaddr = 0.0.0.0` by default when `ip dhcp snooping` is enabled, causing downstream IOS DHCP servers to reject untrusted relay frames unless `no ip dhcp snooping information option` is configured on the access switch (or `ip dhcp relay information trust-all` on the server).
2. **Cisco IOU L2 Software TCAM Note:** On virtualized IOU L2 (`I86BI_LINUXL2`), `ip verify source` installs a hardware-emulated port ACL without software TCAM matching; **Dynamic ARP Inspection (`ip arp inspection vlan 10`)** validates every host's IP-to-MAC tuple against the exact same DHCP Snooping Binding Database in software without dropping valid frames.
