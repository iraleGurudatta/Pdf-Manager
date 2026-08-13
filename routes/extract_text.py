import os
import logging
from flask import Blueprint, request, jsonify, current_app, Response
import pdfplumber
from pypdf import PdfReader

from utils.pdf_utils import validate_file, get_temp_filepath

logger = logging.getLogger(__name__)
extract_text_bp = Blueprint('extract_text', __name__)

@extract_text_bp.route('/api/extract-text', methods=['POST'])
def extract_pdf_text():
    """
    POST /api/extract-text
    Form parameters:
      - file: PDF file
      - format: 'json' | 'plain' | 'txt' (default 'json')
    """
    temp_path = None
    try:
        file_obj = request.files.get('file')
        if not file_obj:
            return jsonify({"error": "No PDF file provided under key 'file'.", "code": "MISSING_FILE"}), 400

        is_valid, err_msg = validate_file(file_obj, file_obj.filename)
        if not is_valid:
            return jsonify({"error": err_msg, "code": "INVALID_FILE"}), 400

        fmt = request.form.get('format', 'json').lower()

        temp_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="extract_input", extension="pdf")
        file_obj.save(temp_path)

        pages_data = []
        full_text_parts = []

        with pdfplumber.open(temp_path) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                p_text = page.extract_text() or ""
                full_text_parts.append(f"--- Page {idx} ---\n{p_text}")

                if fmt == 'json':
                    # Extract structured page layout blocks
                    words = page.extract_words()
                    pages_data.append({
                        "page": idx,
                        "word_count": len(words),
                        "text": p_text,
                        "words": words
                    })

        os.remove(temp_path)
        full_plain_text = "\n\n".join(full_text_parts)

        if fmt in ['txt', 'file']:
            out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="extracted_text", extension="txt")
            with open(out_path, 'w', encoding='utf-8') as out_f:
                out_f.write(full_plain_text)
            
            file_size = os.path.getsize(out_path)
            return jsonify({
                "message": "Text extracted successfully to downloadable .txt file.",
                "filename": out_fname,
                "download_url": f"/api/download/{out_fname}",
                "character_count": len(full_plain_text),
                "size_bytes": file_size
            }), 200

        elif fmt == 'plain':
            return Response(full_plain_text, mimetype='text/plain')

        else: # default 'json'
            return jsonify({
                "message": "Text extracted successfully.",
                "total_pages": len(pages_data),
                "character_count": len(full_plain_text),
                "full_text": full_plain_text,
                "pages": pages_data
            }), 200

    except Exception as e:
        logger.exception("Unexpected error in /api/extract-text")
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
