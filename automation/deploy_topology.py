import requests
import time
import sys
import os

GNS3_URL = "http://127.0.0.1:3088/v2"
PROJECT_NAME = "HCIP_Adv_SwitchSec_Lab5"
CUSTOM_PROJECT_PATH = r"C:\Users\User\Desktop\LABO\Advanced Routing & Switching\LAB 5 Ethernet Switching Security\HCIP_Adv_SwitchSec_Lab5"

def get_templates():
    r = requests.get(f"{GNS3_URL}/templates")
    r.raise_for_status()
    return r.json()

def create_project(name, custom_path=None):
    r = requests.get(f"{GNS3_URL}/projects")
    r.raise_for_status()
    for p in r.json():
        if p['name'] == name:
            project_id = p['project_id']
            requests.post(f"{GNS3_URL}/projects/{project_id}/open")
            for endpoint, key in [("links", "link_id"), ("nodes", "node_id"), ("drawings", "drawing_id")]:
                res = requests.get(f"{GNS3_URL}/projects/{project_id}/{endpoint}")
                if res.status_code == 200:
                    for item in res.json():
                        requests.delete(f"{GNS3_URL}/projects/{project_id}/{endpoint}/{item[key]}")
            return project_id

    payload = {"name": name}
    if custom_path:
        payload["path"] = custom_path.replace("\\", "/")
    r = requests.post(f"{GNS3_URL}/projects", json=payload)
    r.raise_for_status()
    project_id = r.json()['project_id']
    requests.post(f"{GNS3_URL}/projects/{project_id}/open")
    return project_id

def create_node(project_id, name, template_id, x, y):
    data = {"name": name, "x": x, "y": y}
    r = requests.post(f"{GNS3_URL}/projects/{project_id}/templates/{template_id}", json=data)
    if r.status_code == 404:
        r = requests.post(f"{GNS3_URL}/projects/{project_id}/nodes", json={"name": name, "template_id": template_id, "x": x, "y": y})
    r.raise_for_status()
    return r.json()['node_id']

def create_link(project_id, node1_id, port1, node2_id, port2):
    a1, p1 = map(int, port1.split('/'))
    a2, p2 = map(int, port2.split('/'))
    data = {
        "nodes": [
            {"node_id": node1_id, "adapter_number": a1, "port_number": p1},
            {"node_id": node2_id, "adapter_number": a2, "port_number": p2}
        ]
    }
    r = requests.post(f"{GNS3_URL}/projects/{project_id}/links", json=data)
    r.raise_for_status()

def add_label(project_id, text, x, y, font_size=11, color="#e2e8f0", bold=False):
    padding_x = 6
    padding_y = 4
    char_width = font_size * 0.62
    width = int(len(text) * char_width + padding_x * 2)
    height = int(font_size * 1.45 + padding_y * 2)
    weight = "bold" if bold else "normal"

    svg = (
        f'<svg width="{width}" height="{height}">'
        f'<text x="{padding_x}" y="{int(font_size * 1.1) + padding_y}" '
        f'font-family="Arial, sans-serif" font-size="{font_size}" font-weight="{weight}" fill="{color}">'
        f'{text}'
        f'</text></svg>'
    )
    requests.post(f"{GNS3_URL}/projects/{project_id}/drawings", json={"x": int(x), "y": int(y), "z": 1, "svg": svg})

def add_callout_box(project_id, text, x, y):
    # Matches Huawei Figure 5-1 soft yellow callout box with pointer arrow next to S3
    svg = (
        f'<svg width="240" height="36">'
        f'<polygon points="0,18 14,12 14,24" fill="#f0c36d" />'
        f'<rect x="14" y="2" width="224" height="32" rx="3" ry="3" fill="#fff8c5" stroke="#f0c36d" stroke-width="1.5" />'
        f'<text x="26" y="22" font-family="Arial, sans-serif" font-size="12" font-weight="bold" fill="#e86f51">{text}</text>'
        f'</svg>'
    )
    requests.post(f"{GNS3_URL}/projects/{project_id}/drawings", json={"x": int(x), "y": int(y), "z": 1, "svg": svg})

def add_box(project_id, x, y, width, height, stroke_color="#29b6f6", fill_color="#38bdf8", fill_opacity="0.06", stroke_width=2):
    svg = (
        f'<svg width="{width}" height="{height}">'
        f'<rect x="1" y="1" width="{width-2}" height="{height-2}" fill="{fill_color}" fill-opacity="{fill_opacity}" '
        f'stroke="{stroke_color}" stroke-width="{stroke_width}" rx="12" ry="12" />'
        f'</svg>'
    )
    requests.post(f"{GNS3_URL}/projects/{project_id}/drawings", json={"x": int(x), "y": int(y), "z": 0, "svg": svg})

def draw_topology_annotations(project_id):
    # Exact Huawei Figure 5-1 layout and colors tuned for dark mode:
    # S3 at (0, -210), S1 at (0, -40), R1 at (-180, 150), R2 at (180, 150)

    # S3 Yellow Callout Box (right next to S3)
    add_callout_box(project_id, "VLANIF 10  172.16.10.254/24", 65, -203)

    # S3 <-> S1 Vertical Link Labels
    add_label(project_id, "GE0/0/1 (e0/1)", -110, -155, font_size=10, color="#e2e8f0")
    add_label(project_id, "GE0/0/12 (e0/3)", -118, -70, font_size=10, color="#e2e8f0")

    # Port Isolation Group Cyan Box (Enclosing R1 and R2, touching S1 bottom)
    add_box(project_id, -295, -5, 640, 265, stroke_color="#29b6f6", fill_color="#38bdf8", fill_opacity="0.06", stroke_width=2)

    # S1 -> R1 Link Labels
    add_label(project_id, "GE0/0/1 (e0/1)", -130, 12, font_size=10, color="#e2e8f0")
    add_label(project_id, "GE0/0/3 (e0/0)", -275, 95, font_size=10, color="#e2e8f0")
    add_label(project_id, "172.16.10.1/24", -275, 113, font_size=10, color="#7dd3fc", bold=True)

    # S1 -> R2 Link Labels
    add_label(project_id, "GE0/0/2 (e0/2)", 75, 12, font_size=10, color="#e2e8f0")
    add_label(project_id, "GE0/0/4 (e0/0)", 215, 95, font_size=10, color="#e2e8f0")
    add_label(project_id, "172.16.10.2/24", 215, 113, font_size=10, color="#7dd3fc", bold=True)

    # Bottom Box Title
    add_label(project_id, "Port isolation group", -55, 226, font_size=13, color="#f27c63", bold=True)

def main():
    print(f"Connecting to GNS3 at {GNS3_URL}...")
    try:
        templates = get_templates()
    except Exception as e:
        print(f"Error: Unable to connect to GNS3 ({e}). Please ensure GNS3 is running.")
        sys.exit(1)

    l2_template_id = None
    l3_template_id = None

    for t in templates:
        if t.get('template_type') == 'iou' and ('l2' in t['name'].lower() or 'switch' in t['name'].lower()):
            l2_template_id = t['template_id']
            print(f"Selected IOU Switch template: {t['name']}")
            break

    for t in templates:
        if t.get('template_type') == 'iou' and ('l3' in t['name'].lower() or 'router' in t['name'].lower()):
            l3_template_id = t['template_id']
            print(f"Selected IOU Router template: {t['name']}")
            break

    if not l2_template_id or not l3_template_id:
        print("Error: Required IOU templates not found in GNS3.")
        sys.exit(1)

    print(f"Creating project '{PROJECT_NAME}' in '{CUSTOM_PROJECT_PATH}'...")
    project_id = create_project(PROJECT_NAME, CUSTOM_PROJECT_PATH)
    print(f"Project ID: {project_id}")

    # Spawning 4 nodes strictly matching Huawei Figure 5-1:
    # S3 directly above S1, R1 bottom-left, R2 bottom-right
    print("Spawning nodes S3, S1, R1, R2...")
    s3_id = create_node(project_id, "S3", l2_template_id, 0, -210)
    s1_id = create_node(project_id, "S1", l2_template_id, 0, -40)
    r1_id = create_node(project_id, "R1", l3_template_id, -180, 150)
    r2_id = create_node(project_id, "R2", l3_template_id, 180, 150)

    print("Cabling devices...")
    # S3 e0/1 (GE0/0/1) <-> S1 e0/3 (GE0/0/12) - Trunk VLAN 10
    create_link(project_id, s3_id, "0/1", s1_id, "0/3")
    # S1 e0/1 (GE0/0/1) <-> R1 e0/0 (GE0/0/3) - Access VLAN 10
    create_link(project_id, s1_id, "0/1", r1_id, "0/0")
    # S1 e0/2 (GE0/0/2) <-> R2 e0/0 (GE0/0/4) - Access VLAN 10
    create_link(project_id, s1_id, "0/2", r2_id, "0/0")

    print("Drawing Figure 5-1 boxes, callout, and labels...")
    draw_topology_annotations(project_id)

    print("Starting all 4 virtual nodes...")
    requests.post(f"{GNS3_URL}/projects/{project_id}/nodes/start")

    print("\n[SUCCESS] Lab 5 topology created, cabled, and labeled!")
    print(f"Project: {PROJECT_NAME}")
    print(f"Location: {CUSTOM_PROJECT_PATH}")

if __name__ == "__main__":
    main()
