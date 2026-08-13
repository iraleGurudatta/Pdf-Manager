import os
import io
import logging
from flask import Blueprint, request, jsonify, current_app
from PIL import Image
from docx import Document
import pdfplumber
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

from utils.pdf_utils import validate_file, get_temp_filepath, create_zip_archive, ALLOWED_CONVERT_EXTENSIONS

logger = logging.getLogger(__name__)
convert_bp = Blueprint('convert', __name__)

def render_pdf_to_images(pdf_path, image_format='png'):
    """
    Renders PDF pages to images.
    Tries pdf2image (poppler) first, and falls back to pypdfium2 / PyMuPDF (fitz) if poppler is missing.
    Returns list of PIL Image objects.
    """
    images = []
    
    # Try PyMuPDF (fitz) first as it is super fast and requires no external poppler binary
    try:
        import fitz
        doc = fitz.open(pdf_path)
        for page in doc:
            pix = page.get_pixmap(dpi=150)
            img_bytes = pix.tobytes(image_format.lower())
            img = Image.open(io.BytesIO(img_bytes))
            images.append(img)
        doc.close()
        logger.info(f"Rendered {len(images)} PDF pages using PyMuPDF.")
        return images
    except Exception as fitz_err:
        logger.debug(f"PyMuPDF rendering fallback attempt failed: {fitz_err}")

    # Try pdf2image next
    try:
        from pdf2image import convert_from_path
        images = convert_from_path(pdf_path, dpi=150)
        logger.info(f"Rendered {len(images)} PDF pages using pdf2image.")
        return images
    except Exception as pdf2img_err:
        logger.debug(f"pdf2image failed: {pdf2img_err}")

    # Try pypdfium2 as another pure Python binary fallback
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        for i in range(len(pdf)):
            page = pdf[i]
            pil_image = page.render(scale=2).to_pil()
            images.append(pil_image)
        pdf.close()
        logger.info(f"Rendered {len(images)} PDF pages using pypdfium2.")
        return images
    except Exception as pdfium_err:
        logger.error(f"All rendering backends failed to render PDF pages: {pdfium_err}")
        raise RuntimeError("Failed to render PDF to images. Ensure PyMuPDF or pypdfium2 is installed.")

@convert_bp.route('/api/convert', methods=['POST'])
def convert_document():
    """
    POST /api/convert
    Accepts input files and parameter 'target_format' ('docx', 'png', 'jpg', 'pdf').
    Auto-detects conversion direction based on uploaded file mime/extension and target_format.
    """
    temp_files = []
    try:
        target_format = request.form.get('target_format', '').lower().strip()
        if not target_format:
            return jsonify({"error": "Missing parameter 'target_format'.", "code": "MISSING_PARAM"}), 400

        uploaded_files = request.files.getlist('files') or request.files.getlist('files[]')
        if not uploaded_files or not uploaded_files[0].filename:
            single_file = request.files.get('file')
            if single_file:
                uploaded_files = [single_file]

        if not uploaded_files:
            return jsonify({"error": "No input files provided for conversion.", "code": "MISSING_FILE"}), 400

        # Validate input files
        for f in uploaded_files:
            is_valid, err_msg = validate_file(f, f.filename, allowed_extensions=ALLOWED_CONVERT_EXTENSIONS)
            if not is_valid:
                return jsonify({"error": f"File '{f.filename}': {err_msg}", "code": "INVALID_FILE"}), 400

        # Case 1: PDF -> DOCX
        if target_format == 'docx':
            first_file = uploaded_files[0]
            if not first_file.filename.lower().endswith('.pdf'):
                return jsonify({"error": "Target format 'docx' requires a PDF input file.", "code": "INVALID_CONVERSION"}), 400

            pdf_temp, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="conv_input", extension="pdf")
            first_file.save(pdf_temp)
            temp_files.append(pdf_temp)

            doc = Document()
            doc.add_heading('Converted Document', level=1)

            with pdfplumber.open(pdf_temp) as pdf:
                for page_num, page in enumerate(pdf.pages, start=1):
                    doc.add_heading(f"Page {page_num}", level=2)
                    text = page.extract_text()
                    if text:
                        for line in text.split('\n'):
                            if line.strip():
                                doc.add_paragraph(line.strip())
                    
                    # Extract tables if present
                    tables = page.extract_tables()
                    for table_data in tables:
                        if not table_data:
                            continue
                        t_rows = len(table_data)
                        t_cols = len(table_data[0]) if t_rows > 0 else 0
                        if t_rows > 0 and t_cols > 0:
                            word_table = doc.add_table(rows=t_rows, cols=t_cols)
                            word_table.style = 'Table Grid'
                            for r_idx, row in enumerate(table_data):
                                for c_idx, cell_val in enumerate(row):
                                    word_table.cell(r_idx, c_idx).text = str(cell_val or '')
                            doc.add_paragraph() # Spacer

            out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="converted", extension="docx")
            doc.save(out_path)

            for p in temp_files:
                if os.path.exists(p):
                    os.remove(p)

            file_size = os.path.getsize(out_path)
            return jsonify({
                "message": "PDF converted to DOCX successfully.",
                "filename": out_fname,
                "download_url": f"/api/download/{out_fname}",
                "target_format": "docx",
                "size_bytes": file_size
            }), 200

        # Case 2: PDF -> PNG / JPG
        elif target_format in ['png', 'jpg', 'jpeg']:
            first_file = uploaded_files[0]
            if not first_file.filename.lower().endswith('.pdf'):
                return jsonify({"error": f"Target format '{target_format}' requires a PDF input file.", "code": "INVALID_CONVERSION"}), 400

            pdf_temp, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="conv_input", extension="pdf")
            first_file.save(pdf_temp)
            temp_files.append(pdf_temp)

            fmt = 'png' if target_format == 'png' else 'jpeg'
            ext = 'png' if target_format == 'png' else 'jpg'

            pil_images = render_pdf_to_images(pdf_temp, image_format=fmt)
            
            if len(pil_images) == 1:
                out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="page_1", extension=ext)
                pil_images[0].save(out_path, format=fmt.upper())
                file_size = os.path.getsize(out_path)
                result_type = ext
            else:
                archive_map = {}
                img_paths = []
                for idx, img in enumerate(pil_images, start=1):
                    p_path, _ = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix=f"page_{idx}", extension=ext)
                    img.save(p_path, format=fmt.upper())
                    img_paths.append(p_path)
                    archive_map[f"page_{idx}.{ext}"] = p_path
                
                out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="pdf_images", extension="zip")
                create_zip_archive(archive_map, out_path)
                for p in img_paths:
                    if os.path.exists(p):
                        os.remove(p)
                file_size = os.path.getsize(out_path)
                result_type = "zip"

            for p in temp_files:
                if os.path.exists(p):
                    os.remove(p)

            return jsonify({
                "message": f"PDF converted to {target_format.upper()} successfully.",
                "filename": out_fname,
                "download_url": f"/api/download/{out_fname}",
                "result_type": result_type,
                "image_count": len(pil_images),
                "size_bytes": file_size
            }), 200

        # Case 3: Images/DOCX -> PDF
        elif target_format == 'pdf':
            first_ext = uploaded_files[0].filename.rsplit('.', 1)[-1].lower()

            if first_ext in ['png', 'jpg', 'jpeg', 'webp']:
                # Combine uploaded images into a single PDF
                pil_images = []
                for img_file in uploaded_files:
                    temp_img_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="img_input", extension=first_ext)
                    img_file.save(temp_img_path)
                    temp_files.append(temp_img_path)
                    
                    im = Image.open(temp_img_path)
                    if im.mode != 'RGB':
                        im = im.convert('RGB')
                    pil_images.append(im)

                if not pil_images:
                    return jsonify({"error": "No valid images could be opened.", "code": "IMAGE_READ_ERROR"}), 400

                out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="images_converted", extension="pdf")
                
                # Save primary image with rest appended as PDF pages
                pil_images[0].save(out_path, save_all=True, append_images=pil_images[1:])

                for p in temp_files:
                    if os.path.exists(p):
                        os.remove(p)

                file_size = os.path.getsize(out_path)
                return jsonify({
                    "message": f"Converted {len(pil_images)} image(s) to PDF successfully.",
                    "filename": out_fname,
                    "download_url": f"/api/download/{out_fname}",
                    "image_count": len(pil_images),
                    "size_bytes": file_size
                }), 200

            elif first_ext == 'docx':
                # Convert DOCX -> PDF
                docx_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="docx_input", extension="docx")
                uploaded_files[0].save(docx_path)
                temp_files.append(docx_path)

                doc = Document(docx_path)
                out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="docx_converted", extension="pdf")

                styles = getSampleStyleSheet()
                normal_style = styles['Normal']
                heading_style = styles['Heading1']

                pdf_doc = SimpleDocTemplate(out_path, pagesize=letter)
                story = []

                for p in doc.paragraphs:
                    text = p.text.strip()
                    if not text:
                        story.append(Spacer(1, 6))
                        continue
                    if p.style.name.startswith('Heading'):
                        story.append(Paragraph(text, heading_style))
                    else:
                        story.append(Paragraph(text, normal_style))
                    story.append(Spacer(1, 6))

                for t in doc.tables:
                    t_data = []
                    for row in t.rows:
                        t_data.append([cell.text.strip() for cell in row.cells])
                    if t_data:
                        r_table = Table(t_data)
                        r_table.setStyle(TableStyle([
                            ('BACKGROUND', (0,0), (-1,0), colors.lightgrey),
                            ('GRID', (0,0), (-1,-1), 1, colors.black),
                            ('PADDING', (0,0), (-1,-1), 4),
                        ]))
                        story.append(r_table)
                        story.append(Spacer(1, 10))

                pdf_doc.build(story)

                for p in temp_files:
                    if os.path.exists(p):
                        os.remove(p)

                file_size = os.path.getsize(out_path)
                return jsonify({
                    "message": "DOCX converted to PDF successfully.",
                    "filename": out_fname,
                    "download_url": f"/api/download/{out_fname}",
                    "size_bytes": file_size
                }), 200
            else:
                return jsonify({"error": f"Unsupported input format '.{first_ext}' for target 'pdf'.", "code": "UNSUPPORTED_INPUT"}), 400

        else:
            return jsonify({"error": f"Unsupported target format '{target_format}'. Allowed: docx, png, jpg, pdf.", "code": "INVALID_TARGET_FORMAT"}), 400

    except Exception as e:
        logger.exception("Unexpected error in /api/convert")
        for p in temp_files:
            if os.path.exists(p):
                os.remove(p)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
