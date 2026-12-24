# ตั้งค่าให้ Claude อัปโหลดคลิปขึ้น YouTube อัตโนมัติ

ทำครั้งเดียว ใช้เวลาประมาณ 15–20 นาที ต้องทำบนคอมพิวเตอร์ (ไม่แนะนำมือถือ)
และล็อกอินด้วยบัญชี Google ที่เป็นเจ้าของช่อง YouTube

> ⚠️ **ข้อจำกัดของ YouTube:** คลิปที่อัปโหลดผ่าน API จะเป็น **ส่วนตัว (Private)** เสมอ
> จนกว่าโปรเจกต์จะผ่านการตรวจสอบของ YouTube ทุกเช้าคุณต้องเข้า YouTube Studio
> แล้วกดเปลี่ยนเป็น "สาธารณะ" เอง (ดูขั้นที่ 5)

---

## ขั้นที่ 1: สร้างโปรเจกต์และเปิด YouTube API

1. เข้า https://console.cloud.google.com/ แล้วล็อกอินด้วยบัญชีเจ้าของช่อง
   (ถ้าเป็นครั้งแรก ให้ยอมรับข้อตกลงการใช้งาน)
2. กดชื่อโปรเจกต์ที่แถบด้านบน → **New project** → ตั้งชื่อ เช่น `ru-laew-wow` → **Create**
3. ตรวจว่าแถบด้านบนเลือกโปรเจกต์ใหม่อยู่ แล้วเข้า
   https://console.cloud.google.com/apis/library/youtube.googleapis.com → กด **Enable**

## ขั้นที่ 2: ตั้งค่าหน้าขอสิทธิ์ (OAuth consent screen)

1. เข้า https://console.cloud.google.com/auth/overview → กด **Get started**
2. **App name:** `รู้แล้วว้าว uploader` และ **User support email:** อีเมลของคุณ → Next
3. **Audience:** เลือก **External** → Next
4. **Contact information:** ใส่อีเมลของคุณ → Next → ติ๊กยอมรับ → **Create**
5. ไปที่เมนู **Audience** ด้านซ้าย → กด **Publish app** → **Confirm**
   (สถานะต้องเป็น *In production* ไม่อย่างนั้นสิทธิ์จะหมดอายุทุก 7 วัน
   ไม่ต้องยื่นขอ verify เพราะใช้เองคนเดียว)

## ขั้นที่ 3: สร้างกุญแจสำหรับโปรแกรม (OAuth client)

1. เข้า https://console.cloud.google.com/auth/clients → **Create client**
2. **Application type:** เลือก **Desktop app** ตั้งชื่ออะไรก็ได้ → **Create**
3. กด **Download JSON** แล้วเปลี่ยนชื่อไฟล์เป็น `client_secret.json`
   **ห้ามส่งไฟล์นี้ในแชต**

## ขั้นที่ 4: รันสคริปต์ขอสิทธิ์บนคอมของคุณ

ต้องมี Python 3 ในเครื่อง (Mac มีอยู่แล้ว ส่วน Windows ติดตั้งได้จาก https://www.python.org/downloads/ แต่ตอนติดตั้งต้องติ๊ก "Add python to PATH")

1. ดาวน์โหลดสคริปต์จาก GitHub (กด Download raw file):
   https://github.com/napasorn-p/DADS4002-boq-intelligence-platform/blob/claude/zen-lovelace-jj8onx/youtube-clips/youtube_auth.py
2. วาง `youtube_auth.py` กับ `client_secret.json` ไว้ในโฟลเดอร์เดียวกัน เช่น Downloads
3. เปิด Terminal (Mac) หรือ Command Prompt (Windows) แล้วพิมพ์
   ```
   cd Downloads
   python3 youtube_auth.py client_secret.json
   ```
   (Windows ใช้ `python` แทน `python3`)
4. เบราว์เซอร์จะเปิดขึ้น ให้เลือกบัญชีเจ้าของช่อง
   - ถ้าเห็น "Google hasn't verified this app" ให้กด **Advanced** → **Go to รู้แล้วว้าว uploader (unsafe)**
     (เป็นแอปที่คุณสร้างเอง จึงปลอดภัย)
   - ถ้าบัญชีมีหลายช่อง ให้เลือกช่องที่จะลงคลิป
   - กด **Continue / Allow**
5. กลับมาที่ Terminal จะเห็น 3 บรรทัดนี้:
   ```
   YT_CLIENT_ID=...
   YT_CLIENT_SECRET=...
   YT_REFRESH_TOKEN=...
   ```

## ขั้นที่ 5: ใส่ค่าใน Claude (ห้ามวางในแชต)

1. เปิด https://claude.ai/code → กดเมนู environment ที่แถบชื่อเซสชัน
2. เลือก environment ชื่อ **dads4002-boq-intelligence-platform** → **Edit**
   - ใช้ environment นี้ ไม่ใช่ Default เพราะ Default ทุกเซสชันของคุณจะเห็นค่า
3. ในช่อง **Environment variables** วาง 3 บรรทัดจากขั้นที่ 4 → **Save**
4. ลบไฟล์ `client_secret.json` ออกจากเครื่องได้เลย
5. กลับมาพิมพ์บอก Claude ในแชตนี้ว่า **"ใส่แล้ว"**

Claude จะทำต่อให้ดังนี้:
1. เปิดเซสชันใหม่บน environment นั้น
2. ทดลองอัปโหลด EP.19 แบบ Private
3. ย้ายงานประจำวันไปที่เซสชันใหม่ จากนั้นทุกเช้าจะสร้างคลิป อัปโหลด แล้วส่งลิงก์ YouTube มาให้

## หลังจากนั้นทุกเช้า

1. เปิด YouTube Studio → **เนื้อหา (Content)**
2. คลิปใหม่จะเป็น **ส่วนตัว** → กดที่การมองเห็น → เลือก **สาธารณะ** (หรือตั้งเวลาเผยแพร่)
3. ถ้าภาพปกไม่ขึ้น ให้ยืนยันช่องด้วยเบอร์โทรที่ https://www.youtube.com/verify
   ช่องที่ยังไม่ยืนยันจะใส่ภาพปกเองไม่ได้

ถ้าอยากให้คลิปขึ้นเป็นสาธารณะได้เลยโดยไม่ต้องกดเอง ต้องยื่นขอตรวจสอบโปรเจกต์ที่
https://support.google.com/youtube/contact/yt_api_form (ใช้เวลาหลายสัปดาห์)

## ยกเลิกสิทธิ์เมื่อไหร่ก็ได้

เข้า https://myaccount.google.com/permissions → เลือก "รู้แล้วว้าว uploader" → **Remove access**
จากนั้น Claude จะอัปโหลดไม่ได้อีก
