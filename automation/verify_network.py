import telnetlib
import time
import requests
import sys

GNS3_URL = "http://127.0.0.1:3088/v2"
PROJECT_NAME = "HCIP_Adv_SwitchSec_Lab5"

def get_nodes():
    r = requests.get(f"{GNS3_URL}/projects")
    r.raise_for_status()
    project_id = None
    for p in r.json():
        if p['name'] == PROJECT_NAME:
            project_id = p['project_id']
            break
    if not project_id:
        print(f"Error: Project '{PROJECT_NAME}' not found.")
        sys.exit(1)

    r = requests.get(f"{GNS3_URL}/projects/{project_id}/nodes")
    r.raise_for_status()
    return {n['name']: (n.get('console_host', '127.0.0.1'), n.get('console')) for n in r.json() if n.get('console')}

def run_commands_on_node(name, host, port, cmd_list):
    print(f"\n=======================================================")
    print(f"               NODE: {name} ({host}:{port})")
    print(f"=======================================================")
    try:
        tn = telnetlib.Telnet(host, port, timeout=12)
        tn.write(b"\r\n\r\n")
        time.sleep(0.5)
        tn.write(b"terminal length 0\r\n")
        time.sleep(0.5)
        tn.read_very_eager()

        for cmd in cmd_list:
            print(f"\n>>> Running: {cmd}")
            tn.write(cmd.encode('ascii') + b"\r\n")
            wait_sec = 4.0 if cmd.startswith("ping") else 1.0
            time.sleep(wait_sec)
            output = tn.read_very_eager().decode('ascii', errors='ignore')
            print(output.strip())

        tn.close()
    except Exception as e:
        print(f"[-] Error communicating with {name}: {e}")

def main():
    print(f"=== Starting Comprehensive Live Verification for {PROJECT_NAME} ===")
    node_map = get_nodes()

    # 1. Verify DHCP Server & Local Proxy ARP on S3
    print("\n--- 1. Checking DHCP Server Bindings & Gateway Vlan10 (S3) ---")
    if "S3" in node_map:
        run_commands_on_node("S3", *node_map["S3"], [
            "show ip interface brief | include Vlan10",
            "show ip dhcp binding",
            "show running-config interface Vlan10"
        ])

    # 2. Verify DHCP Snooping, IPSG, Port Security & Port Isolation on S1
    print("\n--- 2. Checking DHCP Snooping, IPSG, Port Security & Port Isolation (S1) ---")
    if "S1" in node_map:
        run_commands_on_node("S1", *node_map["S1"], [
            "show ip dhcp snooping binding",
            "show ip arp inspection vlan 10",
            "show ip arp inspection statistics vlan 10",
            "show port-security interface Ethernet0/2",
            "show port-security address",
            "show interfaces Ethernet0/1 switchport | include Protected",
            "show interfaces Ethernet0/2 switchport | include Protected"
        ])

    # 3. Verify R1 DHCP IP, Gateway Ping, Inter-Host Proxy ARP Ping & ARP Table
    print("\n--- 3. Checking R1 DHCP IP, Connectivity & Proxy ARP Table ---")
    if "R1" in node_map:
        run_commands_on_node("R1", *node_map["R1"], [
            "show ip interface brief | include Ethernet0/0",
            "clear arp-cache",
            "ping 172.16.10.254 repeat 3 timeout 1",
            "ping 172.16.10.2 repeat 3 timeout 1",
            "show ip arp"
        ])

    # 4. Verify R2 DHCP IP, Gateway Ping, Inter-Host Proxy ARP Ping & ARP Table
    print("\n--- 4. Checking R2 DHCP IP, Connectivity & Proxy ARP Table ---")
    if "R2" in node_map:
        run_commands_on_node("R2", *node_map["R2"], [
            "show ip interface brief | include Ethernet0/0",
            "ping 172.16.10.254 repeat 3 timeout 1",
            "ping 172.16.10.1 repeat 3 timeout 1",
            "show ip arp"
        ])

    print("\n=======================================================")
    print("      LIVE VERIFICATION EXECUTION COMPLETE")
    print("=======================================================")

if __name__ == "__main__":
    main()
