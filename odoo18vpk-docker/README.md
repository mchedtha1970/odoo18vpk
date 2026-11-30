# odoo18vpk-docker

Odoo 18 VPK สำหรับรันบน Docker เครื่อง local

```
odoo18vpk-docker/
├── INSTALL.md                # คู่มือติดตั้ง / ส่งมอบ Infra
├── VPK_S1/                   # dump + filestore
├── docker/                   # Dockerfile, odoo.conf
├── docker-compose.yml
└── odoo18-custom-addons/     # โมดูล VPK + OCA
```

## รันบนเครื่อง local

```bash
git clone https://github.com/mchedtha1970/odoo18vpk.git odoo18vpk
cd odoo18vpk/odoo18vpk-docker
./docker/clone-oca-addons.sh
cp .env.example .env
docker compose up -d --build
```

เปิด http://localhost:8069 — master password คือ `admin`

รายละเอียดเพิ่มเติมอยู่ที่ `docker/README.md`

## ส่งมอบให้ทีม Infra (host ใหม่)

อ่าน **[INSTALL.md](./INSTALL.md)** แล้วสร้างแพ็กเกจ:

```bash
cd odoo18vpk-docker
./docker/pack-for-infra.sh
# ได้ไฟล์ dist/odoo18vpk-docker-infra-YYYYMMDD.zip
```

ส่ง zip ให้ Infra พร้อมชี้ไปที่ `INSTALL.md` และ `CHECKLIST.txt` ในแพ็กเกจ

ไฟล์ใน `dist/` และ backup ขนาดใหญ่ **ไม่ขึ้น git** (ดู `.gitignore`)
