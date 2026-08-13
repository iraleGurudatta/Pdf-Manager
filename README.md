# PDF Craft — Flask PDF Management Microservice

A multi-route backend offering PDF utility endpoints wrapped in a responsive single-page web UI. Built with Flask, PyPDF, pdfplumber, ReportLab, pdf2image, PyMuPDF, python-docx, Pillow, and Tailwind CSS.

---

## Features

1. **Merge (`POST /api/merge`)**: Combine multiple PDF files into one in order.
2. **Split (`POST /api/split`)**: Extract individual pages (ZIP), page ranges (`1-3, 5`), or split every N pages.
3. **Compress (`POST /api/compress`)**: Downsample embedded images & optimize PDF streams (Quality: Low, Medium, High).
4. **Convert (`POST /api/convert`)**: Convert PDF ↔ DOCX, PDF → Images (PNG/JPG ZIP), or Images/DOCX → PDF.
5. **Watermark (`POST /api/watermark`)**: Add text or image watermarks with custom font, size, color, opacity, rotation, and page range.
6. **Text Edit (`POST /api/edit-text/extract` & `POST /api/edit-text/apply`)**: Extract layout text blocks with metadata, edit block content, and reconstruct the PDF with font fallback warnings.
7. **Extract Text (`POST /api/extract-text`)**: Extract raw plain text or structured layout JSON / `.txt` download.
8. **Health Check (`GET /api/health`)**: Check service status, active temp files, and disk metrics.
9. **File Download (`GET /api/download/<filename>`)**: Download generated results.

---

## Setup & Running Locally

### 1. Prerequisites
- Python 3.11+
- Virtual environment (recommended)

### 2. Installation
```bash
# Clone or navigate to the project root
cd Pdf-Manager

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Run the Microservice
```bash
python app.py
```
The application will be running at `http://localhost:5000`.

---

## cURL API Examples

### 1. Health Check
```bash
curl -X GET http://localhost:5000/api/health
```

### 2. Merge PDFs
```bash
curl -X POST http://localhost:5000/api/merge \
  -F "files=@doc1.pdf" \
  -F "files=@doc2.pdf"
```

### 3. Split PDF
```bash
# Split into all pages (ZIP)
curl -X POST http://localhost:5000/api/split \
  -F "file=@document.pdf" \
  -F "mode=all"

# Extract custom range (1-3, 5)
curl -X POST http://localhost:5000/api/split \
  -F "file=@document.pdf" \
  -F "mode=range" \
  -F "range=1-3,5"
```

### 4. Compress PDF
```bash
curl -X POST http://localhost:5000/api/compress \
  -F "file=@large.pdf" \
  -F "quality=medium"
```

### 5. Convert Document
```bash
# PDF to DOCX
curl -X POST http://localhost:5000/api/convert \
  -F "files=@document.pdf" \
  -F "target_format=docx"

# PDF to PNG images ZIP
curl -X POST http://localhost:5000/api/convert \
  -F "files=@document.pdf" \
  -F "target_format=png"

# Images to PDF
curl -X POST http://localhost:5000/api/convert \
  -F "files=@image1.png" \
  -F "files=@image2.jpg" \
  -F "target_format=pdf"
```

### 6. Watermark PDF
```bash
# Text Watermark
curl -X POST http://localhost:5000/api/watermark \
  -F "file=@document.pdf" \
  -F "type=text" \
  -F "text=CONFIDENTIAL" \
  -F "font_size=42" \
  -F "color=#FF0000" \
  -F "opacity=0.3" \
  -F "rotation=45" \
  -F "position=center"

# Image Watermark
curl -X POST http://localhost:5000/api/watermark \
  -F "file=@document.pdf" \
  -F "type=image" \
  -F "watermark_image=@logo.png" \
  -F "opacity=0.4"
```

### 7. Edit Text
```bash
# Step 1: Extract Text Blocks
curl -X POST http://localhost:5000/api/edit-text/extract \
  -F "file=@document.pdf"

# Step 2: Apply Text Edits
curl -X POST http://localhost:5000/api/edit-text/apply \
  -F "file=@document.pdf" \
  -F 'edits=[{"page": 1, "block_id": 0, "text": "Updated Header Text", "x0": 100, "top": 100, "font_name": "Helvetica", "font_size": 14}]'
```

### 8. Extract Text
```bash
curl -X POST http://localhost:5000/api/extract-text \
  -F "file=@document.pdf" \
  -F "format=json"
```

### 9. Download File
```bash
curl -O http://localhost:5000/api/download/<filename>
```
