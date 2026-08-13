import os
import io
import json
import logging
from flask import Blueprint, request, jsonify, current_app
import pdfplumber
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.colors import HexColor

from utils.pdf_utils import validate_file, get_temp_filepath
from utils.font_utils import get_best_font_match

logger = logging.getLogger(__name__)
edit_text_bp = Blueprint('edit_text', __name__)

@edit_text_bp.route('/api/edit-text/extract', methods=['POST'])
def extract_text_blocks():
    """
    POST /api/edit-text/extract
    Extracts text blocks with position, font family, font size, page index.
    Returns JSON listing pages and editable blocks.
    """
    temp_path = None
    try:
        file_obj = request.files.get('file')
        if not file_obj:
            return jsonify({"error": "No PDF file provided under key 'file'.", "code": "MISSING_FILE"}), 400

        is_valid, err_msg = validate_file(file_obj, file_obj.filename)
        if not is_valid:
            return jsonify({"error": err_msg, "code": "INVALID_FILE"}), 400

        temp_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="edit_extract", extension="pdf")
        file_obj.save(temp_path)

        extracted_pages = []
        with pdfplumber.open(temp_path) as pdf:
            for p_idx, page in enumerate(pdf.pages, start=1):
                # Extract text words / characters / lines
                words = page.extract_words(extra_attrs=['fontname', 'size'])
                
                # Group words into blocks/lines by top position proximity
                blocks = []
                current_line = []
                last_top = None

                for w in words:
                    top = round(w.get('top', 0), 1)
                    if last_top is None or abs(top - last_top) <= 3.0:
                        current_line.append(w)
                    else:
                        if current_line:
                            blocks.append(current_line)
                        current_line = [w]
                    last_top = top
                
                if current_line:
                    blocks.append(current_line)

                page_blocks = []
                for b_idx, line_words in enumerate(blocks):
                    line_text = " ".join([w['text'] for w in line_words])
                    x0 = min(w['x0'] for w in line_words)
                    x1 = max(w['x1'] for w in line_words)
                    top = min(w['top'] for w in line_words)
                    bottom = max(w['bottom'] for w in line_words)
                    
                    font_names = [w.get('fontname') for w in line_words if w.get('fontname')]
                    font_name = font_names[0] if font_names else "Helvetica"
                    
                    sizes = [w.get('size') for w in line_words if w.get('size')]
                    font_size = round(sum(sizes) / float(len(sizes)), 1) if sizes else 12.0

                    page_blocks.append({
                        "block_id": b_idx,
                        "text": line_text,
                        "x0": round(x0, 2),
                        "top": round(top, 2),
                        "x1": round(x1, 2),
                        "bottom": round(bottom, 2),
                        "font_name": font_name,
                        "font_size": font_size
                    })

                extracted_pages.append({
                    "page": p_idx,
                    "width": float(page.width),
                    "height": float(page.height),
                    "blocks": page_blocks
                })

        os.remove(temp_path)

        return jsonify({
            "message": "Text blocks extracted successfully.",
            "pages": extracted_pages
        }), 200

    except Exception as e:
        logger.exception("Unexpected error in /api/edit-text/extract")
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500

@edit_text_bp.route('/api/edit-text', methods=['POST'])
@edit_text_bp.route('/api/edit-text/apply', methods=['POST'])
def apply_text_edits():
    """
    POST /api/edit-text or POST /api/edit-text/apply
    Form parameters:
      - file: PDF file
      - edits: JSON string array of edits:
        [
          {"page": 1, "block_id": 0, "text": "New replacement text", "x0": 100, "top": 150, "font_name": "ArialMT", "font_size": 12},
          ...
        ]
    """
    temp_path = None
    try:
        file_obj = request.files.get('file')
        if not file_obj:
            return jsonify({"error": "No PDF file provided under key 'file'.", "code": "MISSING_FILE"}), 400

        is_valid, err_msg = validate_file(file_obj, file_obj.filename)
        if not is_valid:
            return jsonify({"error": err_msg, "code": "INVALID_FILE"}), 400

        edits_json = request.form.get('edits', '[]')
        try:
            edits_list = json.loads(edits_json)
        except Exception as json_err:
            return jsonify({"error": f"Invalid 'edits' JSON payload: {json_err}", "code": "INVALID_JSON"}), 400

        if not edits_list:
            return jsonify({"error": "No text block edits provided.", "code": "EMPTY_EDITS"}), 400

        temp_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="edit_apply", extension="pdf")
        file_obj.save(temp_path)

        reader = PdfReader(temp_path)
        total_pages = len(reader.pages)

        # Group edits by 1-indexed page
        edits_by_page = {}
        for item in edits_list:
            p_num = int(item.get('page', 1))
            if p_num not in edits_by_page:
                edits_by_page[p_num] = []
            edits_by_page[p_num].append(item)

        writer = PdfWriter()
        font_substitutions = []

        for p_idx in range(total_pages):
            page_num = p_idx + 1
            page = reader.pages[p_idx]

            if page_num in edits_by_page:
                box = page.mediabox
                p_width = float(box.width)
                p_height = float(box.height)

                packet = io.BytesIO()
                can = canvas.Canvas(packet, pagesize=(p_width, p_height))

                for edit in edits_by_page[page_num]:
                    new_text = edit.get('text', '')
                    orig_font = edit.get('font_name', 'Helvetica')
                    f_size = float(edit.get('font_size', 12.0))
                    
                    x0 = float(edit.get('x0', 50))
                    top = float(edit.get('top', 50))
                    
                    # Convert PDF top coordinate to ReportLab y coordinate (origin bottom-left)
                    y_pos = p_height - top - (f_size * 0.8)

                    # Determine best font match
                    matched_font, substituted, note = get_best_font_match(orig_font)
                    if substituted and note not in font_substitutions:
                        font_substitutions.append(note)

                    # White out previous background box area if dimensions provided
                    w_box = float(edit.get('x1', x0 + (len(new_text)*f_size*0.5))) - x0
                    h_box = f_size * 1.2
                    
                    can.setFillColor(colors.white)
                    can.rect(x0, y_pos - 2, max(w_box, 50), max(h_box, 14), fill=1, stroke=0)

                    # Draw updated text
                    can.setFillColor(colors.black)
                    can.setFont(matched_font, f_size)
                    can.drawString(x0, y_pos, new_text)

                can.save()
                packet.seek(0)

                overlay_reader = PdfReader(packet)
                page.merge_page(overlay_reader.pages[0])

            writer.add_page(page)

        out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="edited_text", extension="pdf")
        with open(out_path, 'wb') as out_f:
            writer.write(out_f)
        writer.close()
        os.remove(temp_path)

        file_size = os.path.getsize(out_path)
        return jsonify({
            "message": "Text edits applied successfully.",
            "filename": out_fname,
            "download_url": f"/api/download/{out_fname}",
            "font_substitutions": font_substitutions,
            "size_bytes": file_size
        }), 200

    except Exception as e:
        logger.exception("Unexpected error in /api/edit-text")
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
