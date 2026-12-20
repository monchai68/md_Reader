# Markdown Reader

![ไอคอน Markdown Reader](assets/app.png)

โปรแกรมเดสก์ท็อปสำหรับ **อ่านและแก้ไขไฟล์ Markdown (`.md`)** บน Windows และ macOS
เขียนด้วย Python + Tkinter ใช้เฉพาะไลบรารีมาตรฐาน ไม่ต้องติดตั้งแพ็กเกจเพิ่ม

## ความสามารถ

- **โหมดอ่าน**: แสดง Markdown เป็นเอกสารที่จัดรูปแบบแล้ว
  - หัวข้อ, ตัวหนา/ตัวเอียง/ขีดฆ่า, โค้ดในบรรทัด, กล่องโค้ด
  - รายการซ้อนชั้น, รายการลำดับเลข, checkbox (`- [x]`)
  - ตาราง, blockquote, กล่องแจ้งเตือนแบบ GitHub (`> [!NOTE]`, `> [!WARNING]` ฯลฯ)
  - ลิงก์ที่คลิกได้ (เว็บ, ไฟล์ `.md` อื่น, และ `#หัวข้อ` ในเอกสารเดียวกัน)
  - รูป PNG/GIF ในเครื่อง
- **โหมดแก้ไข**: ระบายสีไวยากรณ์ Markdown และพิมพ์ต่อรายการให้อัตโนมัติเมื่อกด Enter
- **โหมดแยกจอ**: แก้ไขด้านซ้าย เห็นผลลัพธ์ด้านขวาทันที
- **สารบัญ** ด้านข้าง คลิกเพื่อกระโดดไปยังหัวข้อ
- **แผงไฟล์** ด้านข้าง เปิดดูโฟลเดอร์ในเครื่อง และ **ปักหมุดโฟลเดอร์** ที่ใช้บ่อยไว้ด้านบน
  (คลิกขวาที่โฟลเดอร์ → **ปักหมุดไว้ด้านบน** / **เลิกปักหมุด** บน Mac ใช้ `Ctrl` + คลิกแทนได้)
- **ค้นหา** พร้อมไฮไลต์ทุกตำแหน่งที่พบ
- **ธีมสว่าง / มืด** และ **ขยาย / ย่อตัวอักษร**
- รองรับไฟล์ **UTF-8, UTF-8 BOM, UTF-16 และ TIS-620 (cp874)** และบันทึกกลับด้วยการเข้ารหัสและรูปแบบขึ้นบรรทัด (LF/CRLF) เดิม
- ถ้าไฟล์ถูกแก้ไขจากโปรแกรมอื่น แอปจะโหลดใหม่ให้อัตโนมัติ
- จำไฟล์ล่าสุด ธีม ขนาดตัวอักษร และขนาดหน้าต่าง
- ตั้งให้ **ดับเบิลคลิกไฟล์ `.md` แล้วเปิดด้วยแอปนี้** ได้

## การใช้งาน

### แบบไฟล์ exe (ไม่ต้องมี Python)

ดับเบิลคลิก `dist\MarkdownReader.exe` หรือเปิดไฟล์จากคำสั่ง:

```
MarkdownReader.exe "C:\path\to\file.md"
```

### แบบแอปบน Mac (`.app`)

ย้าย `dist/MarkdownReader.app` ไปไว้ในโฟลเดอร์ **Applications** แล้วดับเบิลคลิกเปิดได้เลย
(วิธีสร้างอยู่ที่หัวข้อ [วิธี build แอป](#วิธี-build-แอป))

### แบบรันจากซอร์สโค้ด

บน Mac ใช้ `python3.12` แทน `python` และต้องมี Tk (`brew install python-tk@3.12`)

ต้องมี Python 3.10 ขึ้นไป (ทดสอบกับ 3.12)

```
python md_reader.py
python md_reader.py "C:\path\to\file.md"
```

## ตั้งให้เปิดไฟล์ .md ด้วยแอปนี้

### macOS

1. ย้าย `MarkdownReader.app` ไปไว้ใน **Applications** แล้วเปิดหนึ่งครั้ง
2. ใน Finder คลิกไฟล์ `.md` หนึ่งไฟล์ แล้วกด `Cmd+I`
3. ที่หัวข้อ **เปิดด้วย (Open with)** เลือก **MarkdownReader** แล้วกด **เปลี่ยนทั้งหมด… (Change All…)**

### Windows

1. ลงทะเบียนแอปกับ Windows (ทำได้โดยไม่ต้องใช้สิทธิ์ผู้ดูแลระบบ) วิธีใดวิธีหนึ่ง:
   - ในแอป: เมนู **⋯ → ตั้งให้เปิดไฟล์ .md ด้วยแอปนี้…**
   - หรือคำสั่ง `MarkdownReader.exe --register` (หรือ `python md_reader.py --register`)
2. คลิกขวาที่ไฟล์ `.md` → **Open with** → **Choose another app**
   → เลือก **Markdown Reader** แล้วกด **Always**

Windows 10/11 ไม่อนุญาตให้โปรแกรมตั้งตัวเองเป็นค่าเริ่มต้น จึงต้องทำขั้นตอนที่ 2 เองหนึ่งครั้ง

> [!IMPORTANT]
> การลงทะเบียนจะจำตำแหน่งของ exe (หรือ `md_reader.py`) ไว้
> ถ้าย้ายไฟล์ไปที่อื่น ให้ลงทะเบียนใหม่จากตำแหน่งใหม่
> แนะนำให้คัดลอก exe ไปไว้ในโฟลเดอร์ถาวร เช่น `C:\Users\<ชื่อผู้ใช้>\Apps\` ก่อนลงทะเบียน

ยกเลิกการลงทะเบียน: `MarkdownReader.exe --unregister`

## คีย์ลัด

บน Mac ใช้ `Cmd` แทน `Ctrl` ได้ทุกคีย์ (`Ctrl` ก็ยังใช้ได้)

| คีย์ลัด | การทำงาน |
|---|---|
| `Ctrl+O` | เปิดไฟล์ |
| `Ctrl+N` | เอกสารใหม่ |
| `Ctrl+S` | บันทึก |
| `Ctrl+Shift+S` | บันทึกเป็น |
| `Ctrl+E` | สลับโหมดอ่าน / แก้ไข |
| `Ctrl+Shift+E` | โหมดแยกจอ (แก้ไขพร้อมดูตัวอย่าง) |
| `Ctrl+F` | ค้นหา |
| `F3` / `Shift+F3` | ผลค้นหาถัดไป / ก่อนหน้า |
| `Ctrl+B` / `Ctrl+I` | ตัวหนา / ตัวเอียง (ขณะแก้ไข) |
| `Ctrl` + `+` / `−` / `0` | ขยาย / ย่อ / ขนาดปกติ (หรือ `Ctrl` + ลูกกลิ้งเมาส์) |
| `Ctrl+Shift+O` | แสดง / ซ่อนสารบัญ |
| `F5` | โหลดไฟล์ใหม่จากดิสก์ |
| `Esc` | ปิดแถบค้นหา |

## วิธี build แอป

แต่ละระบบมีสคริปต์ของตัวเอง และต้อง build บนระบบนั้น

| ระบบ | สคริปต์ | ผลลัพธ์ |
|---|---|---|
| macOS | `build_mac.py` | `dist/MarkdownReader.app` |
| Windows | `build.py` | `dist\MarkdownReader.exe` |

### macOS

ต้องมี [Homebrew](https://brew.sh) ก่อน แล้วเปิด Terminal ในโฟลเดอร์โปรเจกต์

1. เตรียมเครื่องมือ (ทำครั้งแรกครั้งเดียว)

```
brew install python@3.12 python-tk@3.12
python3.12 -m venv .venv
.venv/bin/pip install pyinstaller
```

2. Build

```
.venv/bin/python build_mac.py
```

3. ติดตั้งลงในโฟลเดอร์ Applications (ปิดแอปตัวเก่าก่อน ถ้าเปิดอยู่)

```
rm -rf /Applications/MarkdownReader.app
ditto dist/MarkdownReader.app /Applications/MarkdownReader.app
open /Applications/MarkdownReader.app
```

เมื่อแก้โค้ดแล้วต้องการแอปตัวใหม่ ให้ทำซ้ำเฉพาะข้อ 2 และ 3

> [!NOTE]
> - แอปใช้ได้กับ Mac ที่เป็นชิปแบบเดียวกับเครื่องที่ build (Apple Silicon หรือ Intel)
> - แอปลงลายเซ็นแบบ ad-hoc ไม่ได้ผ่านการรับรองจาก Apple ถ้าคัดลอกไป Mac เครื่องอื่น macOS อาจเตือนก่อนเปิดครั้งแรก

### Windows

ต้องมี Python 3.10 ขึ้นไป แล้วเปิด Command Prompt ในโฟลเดอร์โปรเจกต์

```
python -m venv .venv
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python build.py
```

สคริปต์จะวาดไอคอน `assets\app.ico` แล้ว build เป็นไฟล์เดียวที่ `dist\MarkdownReader.exe`

> [!WARNING]
> บน Windows สคริปต์จะลบโฟลเดอร์ `build` และ `dist` เดิมทั้งหมดก่อน build

> [!NOTE]
> โปรแกรมแอนตี้ไวรัสบางตัวอาจแจ้งเตือนไฟล์ exe ที่สร้างจาก PyInstaller ผิดพลาด (false positive)
> ถ้าเจอปัญหานี้ ให้เพิ่มโฟลเดอร์ `dist` เป็นข้อยกเว้น หรือรันจากซอร์สโค้ดแทน

### เปลี่ยนไอคอน

ไอคอนของ Mac วาดด้วยโค้ดใน `assets/make_icon.swift` ถ้าแก้สีหรือรูปทรง ให้สร้างไฟล์ไอคอนใหม่บน Mac แล้ว build อีกครั้ง

```
swift assets/make_icon.swift
```

คำสั่งนี้ต้องมี Xcode Command Line Tools (`xcode-select --install`)

ไอคอนของ Windows วาดโดยฟังก์ชัน `draw_icon` ใน `build.py` ซึ่งเขียนทับ `assets/app.ico` ทุกครั้งที่ build

### ถ้า build ไม่ผ่าน

| อาการ | วิธีแก้ |
|---|---|
| `ไม่พบ PyInstaller` หรือ `No module named PyInstaller` | ทำขั้นตอนเตรียมเครื่องมือ (สร้าง `.venv` และติดตั้ง PyInstaller) ก่อน |
| `No module named _tkinter` (Mac) | `brew install python-tk@3.12` |
| ไอคอนบน Mac ยังเป็นรูปเก่า | รัน `touch /Applications/MarkdownReader.app` แล้ว `killall Dock` |

## โครงสร้างโปรเจกต์

| ไฟล์ | หน้าที่ |
|---|---|
| `md_reader.py` | ตัวแอป: หน้าต่าง ปุ่ม การเปิด/บันทึกไฟล์ และจุดเริ่มโปรแกรม |
| `md_render.py` | แปลง Markdown เป็นข้อความจัดรูปแบบ และระบายสีในโหมดแก้ไข |
| `win_assoc.py` | ลงทะเบียน / ยกเลิกการเชื่อมโยงไฟล์ `.md` ใน Windows Registry |
| `build.py` | สร้างไอคอนและ build exe สำหรับ Windows ด้วย PyInstaller |
| `build_mac.py` | Build `.app` สำหรับ macOS ด้วย PyInstaller |
| `assets/make_icon.swift` | โค้ดวาดไอคอน สร้างไฟล์ไอคอนทั้งสามไฟล์ด้านล่าง |
| `assets/app.icns` | ไอคอนของแอปบน macOS |
| `assets/app.ico` | ไอคอนของ exe และของหน้าต่างแอป (`build.py` เขียนทับเมื่อ build บน Windows) |
| `assets/app.png` | รูปไอคอนใน README |

การตั้งค่าของผู้ใช้เก็บไว้ที่ `%APPDATA%\MarkdownReader\settings.json` (Windows)
หรือ `~/Library/Application Support/MarkdownReader/settings.json` (macOS)

## ข้อจำกัด

- **ภาษาไทยอาจตัดบรรทัดกลางคำ**: Tkinter ตัดบรรทัดได้เฉพาะตรงช่องว่าง
- **รูปภาพ**: แสดงได้เฉพาะ PNG และ GIF ที่อยู่ในเครื่อง รูปจากเว็บจะแสดงเป็นข้อความแทน
- **HTML ใน Markdown**: ไม่แสดงผล ยกเว้น `<br>`
- **ลากไฟล์มาวาง**: ยังลากไฟล์มาวางในหน้าต่างไม่ได้
