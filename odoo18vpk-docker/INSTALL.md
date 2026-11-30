# Odoo 18 VPK — คู่มือติดตั้งบน Host ใหม่ (Infra)

เอกสารนี้สำหรับทีม Infra ติดตั้ง `odoo18vpk-docker` บน host ใหม่  
Database ที่ใช้: **VPK-S1**

---

## Checklist ส่งมอบ / ตรวจรับ

### สิ่งที่ได้รับจากทีมพัฒนา

- [ ] แพ็กเกจ `odoo18vpk-docker-infra-YYYYMMDD.zip` **หรือ** access ไปยัง git repo
- [ ] ไฟล์ backup `VPK-S1-backup-YYYYMMDD-HHMM.tar.gz` (dump + filestore)
- [ ] ค่าพอร์ต / hostname / URL ที่ต้องการเปิดใช้งาน
- [ ] นโยบายรหัสผ่าน (DB, Odoo master password, OnlyOffice JWT)

### Requirement ของ Host

| รายการ | ค่าแนะนำ |
|--------|----------|
| OS | Linux x86_64 (แนะนำ) |
| Docker | Docker Engine 24+ พร้อม Compose plugin (`docker compose`) |
| CPU | ≥ 4 vCPU |
| RAM | ≥ 8 GB (OnlyOffice กิน memory ค่อนข้างมาก) |
| Disk | ≥ 20 GB ว่าง |
| Network | ดึง image จาก Docker Hub ได้ (`postgres:16`, `odoo:18.0`, `onlyoffice/documentserver:8.3`) |
| Ports | **8069** (Odoo), **8080** (OnlyOffice) — หรือ map ตาม `.env` |

> OnlyOffice ใน `docker-compose.yml` ระบุ `platform: linux/amd64`  
> ถ้า host เป็น ARM ต้องยืนยัน emulation / ทางเลือกกับทีมพัฒนา

### Checklist หลังติดตั้ง

- [ ] `docker compose ps` — service `db`, `odoo`, `onlyoffice` เป็น `running`
- [ ] เปิด `http://<host>:8069` ได้ และเห็น database **VPK-S1**
- [ ] Login เข้า VPK-S1 ได้
- [ ] ไฟล์แนบ / เอกสารเก่าเปิดได้ (filestore ครบ)
- [ ] OnlyOffice ที่ `http://<host>:8080` ขึ้นหน้า welcome / health
- [ ] ใน Odoo → Settings → ONLYOFFICE ค่า JWT ตรงกับ `.env`
- [ ] เปลี่ยนรหัสผ่าน production แล้ว (ดูหัวข้อ Security)

---

## โครงสร้างแพ็กเกจ

```
odoo18vpk-docker/
├── INSTALL.md                 ← ไฟล์นี้
├── README.md
├── docker-compose.yml
├── .env.example
├── docker/
│   ├── Dockerfile
│   ├── odoo.conf
│   ├── requirements-extra.txt
│   ├── clone-oca-addons.sh
│   ├── backup-vpk-s1.sh
│   └── restore-vpk-s1.sh
├── odoo18-custom-addons/      ← โมดูล VPK + OCA (+ OnlyOffice)
└── VPK_S1/                    ← วาง dump/filestore หลังแตก backup
```

> ใน repo จริง `odoo18-custom-addons` อาจเป็น symlink ไปโฟลเดอร์ข้างเคียง  
> แพ็กเกจ zip สำหรับ Infra จะ **รวมโฟลเดอร์จริงแล้ว** ไม่ต้องตาม symlink

---

## วิธีติดตั้ง (จากแพ็กเกจ zip)

### 1) แตกแพ็กเกจ

```bash
unzip odoo18vpk-docker-infra-YYYYMMDD.zip -d /opt
cd /opt/odoo18vpk-docker
```

ปรับ path `/opt` ตามมาตรฐานขององค์กร

### 2) ตั้งค่า environment

```bash
cp .env.example .env
```

แก้ค่าอย่างน้อยดังนี้:

| ตัวแปร | ความหมาย | หมายเหตุ |
|--------|----------|----------|
| `ODOO_PORT` | พอร์ต Odoo บน host | default `8069` |
| `POSTGRES_USER` | user PostgreSQL | ต้องตรงกับ restore script (`odoo`) |
| `POSTGRES_PASSWORD` | รหัส DB | **เปลี่ยนสำหรับ production** |
| `ONLYOFFICE_PORT` | พอร์ต OnlyOffice | default `8080` |
| `ONLYOFFICE_JWT_SECRET` | JWT secret | **เปลี่ยน** แล้วตั้งค่าเดียวกันใน Odoo Settings |

> ถ้าเปลี่ยน `POSTGRES_USER` / `POSTGRES_PASSWORD` ต้องแก้ `docker/odoo.conf` (`db_user` / `db_password`) ให้ตรงด้วย  
> และปรับ `restore-vpk-s1.sh` ให้ใช้ user เดียวกัน (สคริปต์ปัจจุบัน hard-code user `odoo`)

### 3) แตกไฟล์ backup ข้อมูล

ถ้า backup ถูกวางไว้ข้างนอกแพ็กเกจ:

```bash
tar -xzf /path/to/VPK-S1-backup-YYYYMMDD-HHMM.tar.gz -C VPK_S1
ls -la VPK_S1/VPK_S1.dump VPK_S1/filestore/VPK-S1
```

ถ้า backup อยู่ในแพ็กเกจแล้วที่ `VPK_S1/` ให้ข้ามขั้นตอนนี้เมื่อมี `VPK_S1.dump` และ `filestore/VPK-S1` ครบ

### 4) Build และเริ่ม services

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f odoo
```

รอจน Odoo พร้อม (log ไม่ error รัวๆ) แล้ว `Ctrl+C` ออกจาก follow log

### 5) Restore database VPK-S1

```bash
./docker/restore-vpk-s1.sh
```

สคริปต์จะ:

1. รอให้ PostgreSQL พร้อม
2. Drop/Create database `VPK-S1`
3. `pg_restore` จาก `VPK_S1/VPK_S1.dump`
4. ขึ้น service `odoo` อีกครั้ง

Filestore mount อยู่แล้วที่:

`./VPK_S1/filestore` → `/var/lib/odoo/filestore`

### 6) ตรวจระบบ

```text
Odoo:       http://<host>:8069
OnlyOffice: http://<host>:8080
Database:   VPK-S1
```

Master password (หน้าจัดการ DB / `odoo.conf`): ค่าเริ่มต้นคือ `admin` — **ต้องเปลี่ยนใน production**

---

## วิธีติดตั้ง (จาก Git)

ใช้เมื่อ host ต่อ GitHub / Docker Hub ได้ และได้รับไฟล์ backup แยก

```bash
git clone https://github.com/mchedtha1970/odoo18vpk.git
cd odoo18vpk/odoo18vpk-docker

# ดึง OCA / OnlyOffice addon repos (ต้องการ network)
./docker/clone-oca-addons.sh

# ตรวจว่ามีโมดูล VPK ครบใน odoo18-custom-addons/
# (ใน repo โฟลเดอร์นี้อาจเป็น symlink → ต้องมี ../odoo18-custom-addons จริง)

cp .env.example .env
# แก้ .env ตามนโยบาย

tar -xzf /path/to/VPK-S1-backup-YYYYMMDD-HHMM.tar.gz -C VPK_S1
docker compose up -d --build
./docker/restore-vpk-s1.sh
```

> แนะนำส่ง **แพ็กเกจ zip** ให้ Infra มากกว่าให้ clone เอง  
> เพราะโฟลเดอร์ `odoo18-custom-addons` ในเครื่องพัฒนาเป็น symlink และมีโมดูล VPK ที่อาจไม่อยู่ครบใน git remote

---

## คำสั่งดูแลระบบที่ใช้บ่อย

```bash
cd /opt/odoo18vpk-docker   # หรือ path ที่ติดตั้ง

docker compose ps
docker compose logs -f odoo
docker compose logs -f db
docker compose restart odoo
docker compose down          # หยุด แต่เก็บ volume DB
docker compose down -v       # ลบ volume — ข้อมูลใน volume หาย (ระวัง)

# Backup รอบใหม่จาก host นี้
./docker/backup-vpk-s1.sh
# ได้ไฟล์ VPK_S1/VPK-S1-backup-YYYYMMDD-HHMM.tar.gz
```

อัปเดตโมดูลตัวอย่าง:

```bash
docker compose exec odoo odoo -c /etc/odoo/odoo.conf -d VPK-S1 -u vpk_sidebar_menu --stop-after-init
docker compose restart odoo
```

---

## Security / Production hardening

ก่อนเปิดใช้งานจริง:

1. เปลี่ยน `admin_passwd` ใน `docker/odoo.conf`
2. เปลี่ยน `POSTGRES_PASSWORD` ใน `.env` และ `db_password` ใน `odoo.conf` ให้ตรงกัน
3. เปลี่ยน `ONLYOFFICE_JWT_SECRET` แล้วตั้งค่าเดียวกันใน Odoo → Settings → ONLYOFFICE
4. จำกัดการเข้าถึงพอร์ต 8069 / 8080 ด้วย firewall หรือ reverse proxy
5. ถ้ามี reverse proxy (nginx / Traefik):
   - ตั้ง `proxy_mode = True` ใน `docker/odoo.conf`
   - ตั้ง `list_db = False` เมื่อไม่ต้องการให้เลือก DB จากภายนอก
6. เก็บไฟล์ `.env` และ backup นอก git / นอก public share

---

## Troubleshooting สั้นๆ

| อาการ | ตรวจอะไร |
|-------|----------|
| Odoo ขึ้นแต่ไม่มี VPK-S1 | ยังไม่รัน `restore-vpk-s1.sh` หรือ dump หาย |
| Login ได้แต่ไฟล์แนบหาย | ขาด `VPK_S1/filestore/VPK-S1` |
| `restore` fail เรื่อง role/password | `.env` / `odoo.conf` ไม่ตรง หรือ user ไม่ใช่ `odoo` |
| OnlyOffice แก้เอกสารไม่ได้ | JWT ไม่ตรง หรือ URL OnlyOffice จาก browser เข้า host ไม่ได้ |
| พอร์ตชน | เปลี่ยน `ODOO_PORT` / `ONLYOFFICE_PORT` ใน `.env` แล้ว `docker compose up -d` |
| Build ช้า / ดึง image ไม่ได้ | host ออกเน็ต Docker Hub ไม่ได้ — ต้อง mirror / proxy |

ดู log:

```bash
docker compose logs --tail=200 odoo
docker compose logs --tail=200 db
docker compose logs --tail=200 onlyoffice
```

---

## ผู้ติดต่อ / ส่งมอบ

| รายการ | ค่า |
|--------|-----|
| ระบบ | Odoo 18 VPK (`odoo18vpk-docker`) |
| DB name | `VPK-S1` |
| Compose services | `db` (Postgres 16), `odoo`, `onlyoffice` |
| ทีมพัฒนา | (ระบุชื่อ/ช่องทาง) |
| วันที่ส่งมอบ | (ระบุ) |
| ไฟล์ backup ที่ส่ง | (ระบุชื่อไฟล์ + checksum ถ้ามี) |

สร้างแพ็กเกจใหม่จากเครื่องพัฒนา:

```bash
cd odoo18vpk-docker
./docker/pack-for-infra.sh
```
