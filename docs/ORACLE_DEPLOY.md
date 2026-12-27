# Oracle Cloud Always Free Deployment (24/7)

Runs the full Productivity OS stack (`api`, `worker`, `db` PostgreSQL 16) 24/7 while your Mac is off.
Nothing is exposed publicly except SSH (port 22).

## 1. Create the Free VM
1. Sign up at Oracle Cloud (`https://cloud.oracle.com`).
2. **Compute → Instances → Create instance**.
3. **Image:** Ubuntu 24.04 (Minimal).
4. **Shape:**
   - Preferred: `VM.Standard.A1.Flex` (Ampere ARM64, Always Free) — start with **2 OCPUs, 12 GB RAM** (or 1 OCPU, 6 GB RAM).
   - Fallback if ARM is out of capacity: `VM.Standard.E2.1.Micro` (1 GB RAM; reduce `WORKER_CONCURRENCY=2`).
5. **Networking:** keep default public IPv4. Keep Security List closed except **port 22 (SSH)**.
6. **SSH keys:** save the generated private key (`~/.ssh/oracle_pos.key`) and run:
   ```bash
   chmod 600 ~/.ssh/oracle_pos.key
   ```

## 2. Connect & Install Docker on the VM
```bash
ssh -i ~/.ssh/oracle_pos.key ubuntu@<VM_PUBLIC_IP>
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 git postgresql-client-16 openssl
sudo usermod -aG docker ubuntu
exit
```
Reconnect so the `docker` group takes effect:
```bash
ssh -i ~/.ssh/oracle_pos.key ubuntu@<VM_PUBLIC_IP>
```

## 3. Clone & Configure `.env`
```bash
sudo mkdir -p /srv/productivity-os /srv/backups && sudo chown ubuntu:ubuntu /srv/productivity-os /srv/backups
git clone https://github.com/siddhantthakur278-bit/productivity-os.git /srv/productivity-os
cd /srv/productivity-os
cp .env.example .env
chmod 600 .env
```
Edit `/srv/productivity-os/.env` with `nano .env`:
- `API_TOKEN` → `openssl rand -hex 32`
- `POSTGRES_PASSWORD` → `openssl rand -hex 24` (hex only)
- `GITHUB_USERNAME`, `GITHUB_TOKEN`
- `CODEFORCES_HANDLE`
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN`
- `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.5-flash-lite`

## 4. Start the 24/7 Stack
```bash
cd /srv/productivity-os
docker compose up -d --build
docker compose ps
```
Verify:
```bash
curl -s http://127.0.0.1:8000/health
```

## 5. Nightly Encrypted Backups
Generate the encryption key **once** and save a copy **off the server**:
```bash
openssl rand -hex 32 > /home/ubuntu/backup.key && chmod 600 /home/ubuntu/backup.key
crontab -e
```
Add this line (replace `<POSTGRES_PASSWORD>`):
```cron
15 2 * * * cd /srv/productivity-os && PGURL=postgresql://pos:<POSTGRES_PASSWORD>@127.0.0.1:5433/pos BACKUP_KEY_FILE=/home/ubuntu/backup.key BACKUP_DIR=/srv/backups scripts/backup.sh
```

## 6. View `/hud` on Your Mac (Secure SSH Tunnel)
On your MacBook:
```bash
ssh -i ~/.ssh/oracle_pos.key -N -L 8000:127.0.0.1:8000 ubuntu@<VM_PUBLIC_IP>
```
Then run only the dashboard locally (pointing `web/.env.local` `API_TOKEN` to the VM's `API_TOKEN`):
```bash
cd /Users/siddhant/Downloads/AI_AGENTS/web && npm run dev
```
Open `http://127.0.0.1:3000/hud`.
