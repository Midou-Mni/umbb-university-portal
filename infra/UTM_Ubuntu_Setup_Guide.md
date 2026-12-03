# UTM Ubuntu 24.04 LTS Server (ARM64) Setup & Deployment Guide

This guide provides exact, click-by-click steps to build **Environment 1 (Self-Managed Virtualized Infrastructure)** for the **UMBB — Université M'hamed Bougara Boumerdes Portal** on an **Apple Silicon Mac (M1, 8 cores, 8 GB RAM)** using **UTM** with the native **Apple Virtualization** backend, then execute **Part B** (VM inspection & resource scaling), **Part C** (virtual network verification), and **Part D** (Docker deployment & persistence verification).

---

## 1. Why UTM on Apple Silicon & 1:1 VirtualBox Concept Mapping

The project brief references VirtualBox on a physical host. Because Apple Silicon (ARM64 / M1) Macs cannot run VirtualBox x86_64 Ubuntu Server VMs with hardware virtualization (and VirtualBox ARM64 support on macOS remains experimental), **UTM** running Apple's native `Virtualization.framework` is the clean architectural equivalent for running a native ARM64 Linux Server VM.

| Architectural Concept | VirtualBox Equivalent | UTM (Apple Virtualization) Setting | Behavior in This Project |
| :--- | :--- | :--- | :--- |
| **Type-2 Hypervisor** | Oracle VirtualBox | UTM (`Apple Virtualization` backend) | Hardware-accelerated ARM64 guest execution |
| **Guest Architecture** | x86_64 (Intel/AMD hosts) | ARM64 / `aarch64` (Apple Silicon hosts) | Native Ubuntu 24.04 LTS Server ARM64 |
| **Virtual Hardware** | System → Motherboard & Processor | VM Settings → System (Memory & CPU Cores) | Starts at 2 vCPUs / 2 GB RAM → scaled to 4 vCPUs / 3 GB RAM |
| **Virtual Storage** | VDI / VMDK Virtual Hard Disk | VirtIO Block Disk (20 GB) | Dedicated OS + Docker images + `umbb_pgdata` volume |
| **Network Connectivity** | NAT + Host-Only (or Bridged) | **Shared Network** (`vmnet`, `192.168.64.0/24`) | VM gets outbound internet access via NAT **and** direct Host ↔ VM IP reachability (SSH `:22` + HTTP `:8000`) |

---

## 2. Prerequisites

1. **UTM** installed on macOS (`/Applications/UTM.app`).
2. **Ubuntu 24.04 LTS Server ARM64 Installer ISO** (`ubuntu-24.04.x-live-server-arm64.iso`) downloaded locally after approval.
3. At least **25 GB** free disk space on the Mac host.

---

## 3. Creating the Ubuntu 24.04 Server VM in UTM (Part B Baseline)

1. Open **UTM** and click **Create a New Virtual Machine** (`+`).
2. Choose **Virtualize** *(do NOT choose Emulate — Virtualize uses native Apple Silicon hardware virtualization)*.
3. Select **Linux**.
4. Configure the Linux boot screen:
   - Check **`Use Apple Virtualization`** (recommended for native performance and clean `vmnet` Shared Network behavior).
   - Leave **Use Rosetta** unchecked (we run native ARM64 Docker images `python:3.12-slim` and `postgres:16-alpine`).
   - Next to **Boot ISO Image**, click **Browse...** and select `ubuntu-24.04.x-live-server-arm64.iso`.
   - Click **Continue**.
5. Configure **Hardware** (initial Part B baseline for an 8 GB RAM Mac host):
   - **Memory:** `2048` MB (2 GB) — leaves 6 GB for macOS and hypervisor overhead.
   - **CPU Cores:** `2` — provides concurrency without saturating the host.
   - Click **Continue**.
6. Configure **Storage**:
   - **Drive Size:** `20` GiB — ample space for Ubuntu Server, Docker Engine, container images, and PostgreSQL data.
   - Click **Continue**.
7. **Shared Directory:** leave blank (we use Git & SSH for realistic server operations). Click **Continue**.
8. **Summary:**
   - **Name:** `umbb-ubuntu-server`
   - Check **Open VM Settings** before finishing (optional) to verify **Network → Network Mode = Shared Network**.
   - Click **Save**.

---

## 4. Installing Ubuntu 24.04 LTS Server Inside the VM

1. Click the **Play (▶)** button on `umbb-ubuntu-server` in UTM.
2. At the GRUB prompt, select **Try or Install Ubuntu Server** and press `Enter`.
3. Follow the text installer screens:
   - **Language:** English
   - **Keyboard layout:** match your keyboard (default English US)
   - **Type of install:** `Ubuntu Server` (standard)
   - **Network connections:** verify the virtual NIC (`enp0s1` or `eth0`) automatically receives an IPv4 address via DHCP on `192.168.64.x/24`. Note this IP!
   - **Proxy / Mirror:** accept defaults.
   - **Guided storage configuration:** `Use an entire disk` (`20 GB`) with default LVM/ext4 → confirm **Continue**.
   - **Profile setup:**
     - Your name: `UMBB Admin`
     - Server name: `umbb-ubuntu-vm`
     - Username: `umbbadmin`
     - Password: choose a secure lab password and record it.
   - **Ubuntu Pro:** `Skip for now`.
   - **SSH Setup (CRITICAL):** press `Space` to check **`[X] Install OpenSSH server`**.
   - **Featured Server Snaps:** skip all (leave everything unchecked so the server stays lean).
4. Wait for installation and security updates to finish (~3–5 minutes), then select **Reboot Now**.
5. **Eject the Installer ISO:** When prompted to remove installation medium (or right after powering off), click the CD/DVD icon in UTM's top bar → **Clear**, then press `Enter` (or restart the VM) so it boots cleanly from the 20 GB virtual disk.

---

## 5. Part C — Verifying Host ↔ VM Virtual Network Connectivity (Before Docker)

Perform this step **before** installing or deploying the application, as required by Part C of the project brief.

### Inside the Ubuntu VM console
Log in as `umbbadmin` and inspect the network configuration:

```bash
ip -4 -brief addr
ip route
ss -tlnp | grep :22
```

Record the VM's IPv4 address (for example, `192.168.64.3`) and default gateway (`192.168.64.1`).

### From the macOS Physical Host Terminal
Test ICMP reachability and SSH login from macOS to the VM:

```bash
# Replace 192.168.64.X with your VM's actual IP address
ping -c 4 192.168.64.X
ssh umbbadmin@192.168.64.X
```

> **Troubleshooting Notes (macOS + UTM Shared Network):**
> - **macOS Local Network Prompt:** If macOS asks whether Terminal or UTM may access devices on local networks, click **Allow**.
> - **SSH Connection Refused:** Inside the VM, verify `sudo systemctl status ssh` and enable it if needed (`sudo systemctl enable --now ssh`).
> - **Firewall (UFW):** Ubuntu Server leaves UFW inactive by default. If you enable UFW later, explicitly allow SSH and port 8000 (never 5432):
>   ```bash
>   sudo ufw allow 22/tcp
>   sudo ufw allow 8000/tcp
>   sudo ufw enable
>   ```
> - **No IPv4 Address Assigned:** Run `sudo netplan apply` and check `ip -4 addr`. Ensure UTM Network Mode is set to **Shared Network** (not Host-Only if outbound internet is needed).

---

## 6. Part B — Baseline Resource Inspection & Scaling Experiment

Once connected via SSH from your Mac (`ssh umbbadmin@192.168.64.X`), clone the project repository so the inspection scripts are ready:

```bash
git clone https://github.com/Midou-Mni/umbb-university-portal.git
cd umbb-university-portal
```

### Step 6.1 — Capture Baseline Measurements (2 vCPUs / 2 GB RAM)
```bash
./infra/vm-inspect.sh --label "Part B Baseline (2 vCPU / 2 GB RAM, Idle)" --output /tmp/partb-baseline.md
```
Also note macOS **Activity Monitor → Memory** while the VM is running idle.

### Step 6.2 — Scale VM Hardware Resources (2 vCPU / 2 GB → 4 vCPU / 3 GB)
1. Shut down the guest OS cleanly *(never use Force Power Off)*:
   ```bash
   sudo poweroff
   ```
2. Wait until UTM shows `umbb-ubuntu-server` as **Stopped**.
3. Right-click `umbb-ubuntu-server` → **Edit** → **System**:
   - Change **Memory** from `2048` MB to **`3072` MB (3 GB)**.
   - Change **CPU Cores** from `2` to **`4`**.
   - Click **Save**.
4. Start the VM (**▶**), reconnect via SSH, and re-run the inspection script:
   ```bash
   cd ~/umbb-university-portal
   ./infra/vm-inspect.sh --label "Part B Scaled (4 vCPU / 3 GB RAM, Idle)" --output /tmp/partb-scaled.md
   ```
5. Compare `/tmp/partb-baseline.md` and `/tmp/partb-scaled.md`:
   - `nproc` increases from `2` → `4`.
   - `free -h` Mem total increases from ~`1.9 Gi` → ~`2.9 Gi`.
   - The single-core Lab 2 Python benchmark remains similar, while the **4-task parallel CPU benchmark** speeds up noticeably (~1.8×–2.0×) because 4 vCPUs schedule all 4 worker processes concurrently.

---

## 7. Part D — Docker Deployment & Persistence Verification Inside the VM

Keep using the **same** Ubuntu VM from Parts B and C.

### Step 7.1 — Install Docker Engine & Docker Compose v2
```bash
cd ~/umbb-university-portal
./infra/install-docker-ubuntu.sh
newgrp docker
```

### Step 7.2 — Configure Environment & Launch Containers
```bash
cp .env.example .env
# Optional: edit .env to customize ADMIN_PASSWORD or SESSION_SECRET
docker compose up -d --build
docker compose ps
```

Verify both containers (`umbb-web` and `umbb-db`) report `healthy` and that PostgreSQL port `5432` is **NOT** exposed:
```bash
docker port umbb-web    # Expected: 8000/tcp -> 0.0.0.0:8000
docker port umbb-db     # Expected: empty output (NOT exposed!)
ss -tlnp | grep -E '8000|5432'
```

### Step 7.3 — Access from the Physical macOS Host Browser
Open Safari or Chrome on your Mac and navigate to:
- Public Portal: `http://<VM_IP>:8000/`
- Departments: `http://<VM_IP>:8000/departments`
- Announcements: `http://<VM_IP>:8000/announcements`
- Health Endpoint: `http://<VM_IP>:8000/health`
- Admin Login: `http://<VM_IP>:8000/admin/login` (`admin` / `umbb-admin-2026`)

Notice the footer badge displays **`Ubuntu VM + Docker (Self-Managed)`**.

### Step 7.4 — Capture Active Workload Resource Usage (Part B & D)
```bash
./infra/vm-inspect.sh --label "Part D Active (4 vCPU / 3 GB RAM, Docker App Running)" --output /tmp/partd-active.md
```

### Step 7.5 — Prove PostgreSQL Persistence Across Container Recreation
Run the automated verification script (creates a timestamped announcement via Basic Auth API, checks PostgreSQL directly via `psql`, destroys and recreates `umbb-db` via `docker compose rm -sf db && docker compose up -d db`, waits for health, and confirms the record survives in both PostgreSQL and the web API):

```bash
./infra/verify-persistence.sh
```

To verify manually in the browser, refresh `http://<VM_IP>:8000/announcements` — the newly created verification announcement remains visible! *(Pass `--cleanup` to `./infra/verify-persistence.sh --cleanup` if you want the script to delete its synthetic test announcement after passing.)*
