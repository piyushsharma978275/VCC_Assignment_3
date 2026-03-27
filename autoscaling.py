# autoscaler.py
import psutil
import subprocess
import time
import tempfile
import os

# Configuration parameters
GCP_PROJECT = "vcc-assignmet-3rd-assignmet"
REGION_ZONE = "asia-south1-a"
VM_NAME = "piyush-vm"
VM_TYPE = "e2-micro"
BASE_IMAGE_FAMILY = "ubuntu-2204-lts"
BASE_IMAGE_PROJECT = "ubuntu-os-cloud"

USAGE_LIMIT = 75.0
POLL_DELAY = 30  # seconds


def fetch_system_metrics():
    """Collect current CPU and memory usage."""
    cpu_usage = psutil.cpu_percent(interval=2)
    memory_usage = psutil.virtual_memory().percent
    return cpu_usage, memory_usage


def check_vm_status():
    """Verify if the target VM already exists in GCP."""
    cmd = [
        "gcloud", "compute", "instances", "describe", VM_NAME,
        "--zone", REGION_ZONE, "--project", GCP_PROJECT
    ]
    response = subprocess.run(cmd, capture_output=True)
    return response.returncode == 0


def spin_up_instance():
    """Create a new VM instance when threshold is exceeded."""
    print(f"[ALERT] Resource usage crossed {USAGE_LIMIT}%. Initiating scale-out...")

    init_script = """#!/bin/bash
cat << 'EOF' > /home/piyushapp.py
from http.server import BaseHTTPRequestHandler, HTTPServer

class WebHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        self.wfile.write(b"<h1>Auto-Scaled GCP Instance is Running!</h1><BR><h2>Assignment-Piyush-Sharma-Done")
    def log_message(self, format, *args):
        pass

server = HTTPServer(('0.0.0.0', 8080), WebHandler)
server.serve_forever()
EOF
python3 /home/piyushapp.py &
"""

    # Write startup script to temp file
    temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.sh', delete=False)
    temp_file.write(init_script)
    temp_file.close()

    create_cmd = [
        "gcloud", "compute", "instances", "create", VM_NAME,
        "--project", GCP_PROJECT,
        "--zone", REGION_ZONE,
        "--machine-type", VM_TYPE,
        "--image-family", BASE_IMAGE_FAMILY,
        "--image-project", BASE_IMAGE_PROJECT,
        "--tags", "http-server",
        "--no-service-account",
        "--no-scopes",
        "--metadata-from-file", f"startup-script={temp_file.name}"
    ]

    subprocess.run(create_cmd)

    os.remove(temp_file.name)

    # Fetch external IP
    ip_cmd = [
        "gcloud", "compute", "instances", "describe", VM_NAME,
        "--zone", REGION_ZONE,
        "--project", GCP_PROJECT,
        "--format=get(networkInterfaces[0].accessConfigs[0].natIP)"
    ]

    ip_result = subprocess.run(ip_cmd, capture_output=True, text=True)
    vm_ip = ip_result.stdout.strip()

    print(f"[INFO] Instance '{VM_NAME}' successfully launched.")
    print(f"[INFO] Web server available at: http://{vm_ip}:8080")


def tear_down_instance():
    """Delete VM when usage drops below threshold."""
    print(f"[INFO] Usage below {USAGE_LIMIT}%. Scaling in... removing instance.")

    delete_cmd = [
        "gcloud", "compute", "instances", "delete", VM_NAME,
        "--zone", REGION_ZONE,
        "--project", GCP_PROJECT,
        "--quiet"
    ]

    subprocess.run(delete_cmd)
    print(f"[INFO] Instance '{VM_NAME}' removed.")


def monitor_loop():
    """Continuously monitor system and manage scaling."""
    print("Auto-scaling monitor started...")

    while True:
        cpu_val, mem_val = fetch_system_metrics()
        print(f"CPU: {cpu_val}% | Memory: {mem_val}%")

        vm_present = check_vm_status()

        if (cpu_val > USAGE_LIMIT or mem_val > USAGE_LIMIT) and not vm_present:
            spin_up_instance()

        elif cpu_val < USAGE_LIMIT and mem_val < USAGE_LIMIT and vm_present:
            tear_down_instance()

        else:
            if vm_present:
                print(f"[OK] High usage but instance already exists. Skipping creation.")
            else:
                print(f"[OK] Usage normal. No action required.")

        time.sleep(POLL_DELAY)


if __name__ == "__main__":
    monitor_loop()