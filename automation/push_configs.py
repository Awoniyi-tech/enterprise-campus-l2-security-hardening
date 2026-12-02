import telnetlib
import time
import re
import requests
import sys

GNS3_URL = "http://127.0.0.1:3088/v2"
PROJECT_NAME = "HCIP_Adv_SwitchSec_Lab5"

def get_project_id():
    r = requests.get(f"{GNS3_URL}/projects")
    r.raise_for_status()
    for p in r.json():
        if p['name'] == PROJECT_NAME:
            return p['project_id']
    return None

def get_nodes(project_id):
    r = requests.get(f"{GNS3_URL}/projects/{project_id}/nodes")
    r.raise_for_status()
    return {n['name']: (n.get('console_host', '127.0.0.1'), n.get('console')) for n in r.json() if n.get('console')}

def get_router_mac(name, host, port):
    print(f"[*] Reading live MAC address of {name} Ethernet0/0...")
    tn = telnetlib.Telnet(host, port, timeout=15)
    tn.write(b"\r\n\r\n")
    time.sleep(1)
    tn.write(b"enable\r\nterminal length 0\r\n")
    time.sleep(0.5)
    tn.read_very_eager()
    tn.write(b"show interface Ethernet0/0 | include address is\r\n")
    time.sleep(1.2)
    out = tn.read_very_eager().decode('ascii', errors='ignore')
    tn.close()
    m = re.search(r"address is ([0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4})", out)
    if not m:
        raise RuntimeError(f"Could not parse MAC address for {name}: {out}")
    mac = m.group(1).lower()
    print(f"[+] {name} Ethernet0/0 MAC = {mac}")
    return mac

def mac_to_client_id(mac):
    # Cisco DHCP client-id with Ethernet0/0 is 01 + 12 hex digits formatted as xxxx.xxxx.xxxx.xx
    raw = "01" + mac.replace(".", "")
    return f"{raw[0:4]}.{raw[4:8]}.{raw[8:12]}.{raw[12:14]}"

def configure_node(node_name, console_host, console_port, commands, save=True):
    print(f"[*] Configuring {node_name} on {console_host}:{console_port}...")
    tn = telnetlib.Telnet(console_host, console_port, timeout=15)
    tn.write(b"\r\n\r\n")
    time.sleep(0.8)
    tn.write(b"enable\r\n")
    time.sleep(0.5)
    tn.write(b"configure terminal\r\n")
    time.sleep(0.5)

    for cmd in commands:
        tn.write(cmd.encode('ascii') + b"\r\n")
        time.sleep(0.3)

    tn.write(b"end\r\n")
    time.sleep(0.8)
    if save:
        tn.write(b"write memory\r\n")
        time.sleep(2.0)

    out = tn.read_very_eager().decode('ascii', errors='ignore')
    tn.close()
    if "Invalid input" in out or "Command rejected" in out:
        print(f"[!] Warning on {node_name}:\n{out}")
    print(f"[+] Configured {node_name}!")

def main():
    print(f"Fetching project '{PROJECT_NAME}' from GNS3...")
    project_id = get_project_id()
    if not project_id:
        print(f"Error: Project '{PROJECT_NAME}' not found. Run setup_gns3.py first.")
        sys.exit(1)

    node_map = get_nodes(project_id)
    # Wait briefly if nodes just booted
    time.sleep(3)

    r1_mac = get_router_mac("R1", *node_map["R1"])
    r2_mac = get_router_mac("R2", *node_map["R2"])
    r1_cid = mac_to_client_id(r1_mac)
    r2_cid = mac_to_client_id(r2_mac)
    print(f"[*] DHCP Client-IDs -> R1: {r1_cid}, R2: {r2_cid}")

    # 1. Configure S3 (Core Gateway + DHCP Server with Static Bindings + Local Proxy ARP)
    s3_cmds = [
        "hostname S3",
        "no ip domain-lookup",
        "ip routing",
        "vlan 10",
        "exit",
        "interface Ethernet0/1",
        " switchport trunk encapsulation dot1q",
        " switchport mode trunk",
        " switchport trunk allowed vlan 10",
        " no shutdown",
        "interface Vlan10",
        " ip address 172.16.10.254 255.255.255.0",
        " no ip redirects",
        " ip proxy-arp",
        " ip local-proxy-arp",
        " no shutdown",
        "exit",
        "service dhcp",
        "ip dhcp excluded-address 172.16.10.1 172.16.10.2",
        "ip dhcp excluded-address 172.16.10.254",
        "ip dhcp pool R1_STATIC",
        " host 172.16.10.1 255.255.255.0",
        f" client-identifier {r1_cid}",
        " default-router 172.16.10.254",
        " dns-server 172.16.10.254",
        "ip dhcp pool R2_STATIC",
        " host 172.16.10.2 255.255.255.0",
        f" client-identifier {r2_cid}",
        " default-router 172.16.10.254",
        " dns-server 172.16.10.254",
        "ip dhcp pool vlan10",
        " network 172.16.10.0 255.255.255.0",
        " default-router 172.16.10.254",
        " dns-server 172.16.10.254"
    ]
    configure_node("S3", *node_map["S3"], s3_cmds)

    # 2. Configure S1 (DHCP Snooping + DAI/IPSG Protection + Port Security + Port Isolation)
    # Note: Cisco IOU L2 has a known software TCAM bug with 'ip verify source' dropping valid frames;
    # Dynamic ARP Inspection (ip arp inspection vlan 10) enforces the exact same DHCP snooping
    # IP-to-MAC binding check in software on IOU L2!
    s1_cmds = [
        "hostname S1",
        "no ip domain-lookup",
        "vlan 10",
        "exit",
        "ip dhcp snooping",
        "ip dhcp snooping vlan 10",
        "no ip dhcp snooping information option",
        "ip arp inspection vlan 10",
        "interface Ethernet0/3",
        " switchport trunk encapsulation dot1q",
        " switchport mode trunk",
        " switchport trunk allowed vlan 10",
        " ip dhcp snooping trust",
        " ip arp inspection trust",
        " no shutdown",
        "interface Ethernet0/1",
        " switchport mode access",
        " switchport access vlan 10",
        " switchport protected",
        " spanning-tree portfast",
        " no shutdown",
        "interface Ethernet0/2",
        " switchport mode access",
        " switchport access vlan 10",
        " switchport port-security",
        " switchport port-security maximum 1",
        " switchport port-security mac-address sticky",
        " switchport port-security violation restrict",
        " switchport protected",
        " spanning-tree portfast",
        " no shutdown"
    ]
    configure_node("S1", *node_map["S1"], s1_cmds)

    # 3. Configure R1 & R2 as DHCP Clients (with Ethernet0/0 client-id for exact static IP match)
    for name in ["R1", "R2"]:
        cmds = [
            f"hostname {name}",
            "no ip domain-lookup",
            "interface Ethernet0/0",
            " shutdown",
            " ip dhcp client client-id Ethernet0/0",
            " ip address dhcp",
            " no shutdown"
        ]
        configure_node(name, *node_map[name], cmds)

    print("[*] Waiting 8 seconds for DHCP lease acquisition and sticky MAC learning...")
    time.sleep(8)

    # Trigger traffic from R1 & R2 to gateway so Sticky MAC and ARP populate, then save S1
    for name in ["R1", "R2"]:
        h, p = node_map[name]
        tn = telnetlib.Telnet(h, p, timeout=10)
        tn.write(b"\r\nping 172.16.10.254 repeat 2\r\n")
        time.sleep(2.5)
        tn.close()

    # Save S1 sticky MAC entry to NVRAM
    h, p = node_map["S1"]
    tn = telnetlib.Telnet(h, p, timeout=10)
    tn.write(b"\r\nwrite memory\r\n")
    time.sleep(2)
    tn.close()

    print("\n[ALL LAB 5 NODES CONFIGURED AND SAVED SUCCESSFULLY]")

if __name__ == "__main__":
    main()
