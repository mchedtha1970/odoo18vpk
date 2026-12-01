# Deploy vpk.24erp.com

รหัส SSH เก็บใน `vpk-24erp.env` (ไม่ขึ้น git) — copy จาก `vpk-24erp.env.example`

## ครั้งแรก

```bash
cp scripts/deploy/vpk-24erp.env.example scripts/deploy/vpk-24erp.env
# แก้ SSH_PASS ใน vpk-24erp.env
brew install hudochenkov/sshpass/sshpass   # แนะนำ — ไม่งั้นใช้ expect ในสคริปต์
```

## อัปเดตโค้ด + ติดตั้ง vpk_access_role

```bash
./scripts/deploy/vpk-24erp-update.sh
```

## SSH อย่างเดียว

```bash
./scripts/deploy/vpk-24erp-ssh.sh
./scripts/deploy/vpk-24erp-ssh.sh 'git -C /opt/odoo18vpk log -1 --oneline'
```