# Document Quiz Mini Project

โปรเจกต์นี้เป็นเว็บแอป Python ขนาดเล็กสำหรับ:

- อ่านไฟล์ `.docx` และ `.pdf` จากโฟลเดอร์
- รองรับ `.doc` แบบ best-effort พร้อมแจ้งเตือนเมื่ออ่านได้ไม่ครบ
- สร้างแบบทดสอบ 4 ตัวเลือกอัตโนมัติจากข้อความในเอกสาร
- ตรวจคำตอบและสรุปคะแนนทันทีหลังส่งคำตอบ

## โครงสร้าง

- `app.py` เซิร์ฟเวอร์เว็บและ API
- `quiz_engine.py` ตัวอ่านเอกสารและตัวสร้างข้อสอบ
- `static/` หน้าเว็บ
- `documents/` โฟลเดอร์เริ่มต้นสำหรับวางไฟล์เอกสาร
- `tests/smoke_test.py` สคริปต์ทดสอบแบบรวดเร็ว

## วิธีใช้งาน

1. วางไฟล์ `.doc`, `.docx`, `.pdf` ไว้ในโฟลเดอร์ [documents](C:/Users/User/Downloads/Proend%20RO%20HiClass%2013.2/quiz-mini-project/documents)
2. เปิด PowerShell ในโฟลเดอร์โปรเจกต์
3. รันคำสั่ง:

```powershell
& 'C:\Users\User\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' app.py
```

4. เปิดเบราว์เซอร์ที่ `http://127.0.0.1:8000`
5. กรอก path ของโฟลเดอร์เอกสาร หรือใช้ค่าเริ่มต้น แล้วกด `สร้างข้อสอบ`
6. ทำข้อสอบและกด `ตรวจคำตอบ`

## หมายเหตุ

- `.docx` และ `.pdf` จะได้ผลลัพธ์ดีที่สุด
- `.doc` รุ่นเก่าอาจดึงข้อความได้ไม่ครบ เพราะเครื่องนี้ไม่มีตัวแปลง legacy Word พร้อมใช้งาน
- ถ้าต้องการความแม่นขึ้น ควรแปลง `.doc` เป็น `.docx` ก่อน

## ทดสอบแบบรวดเร็ว

```powershell
& 'C:\Users\User\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tests\smoke_test.py
```
