import os
import json
import logging
from flask import Blueprint, request, jsonify, current_app
from pypdf import PdfWriter, PdfReader
from utils.pdf_utils import validate_file, get_temp_filepath

logger = logging.getLogger(__name__)
merge_bp = Blueprint('merge', __name__)

@merge_bp.route('/api/merge', methods=['POST'])
def merge_pdfs():
    """
    POST /api/merge
    Accepts multiple PDF files (multipart/form-data) under key 'files' or 'files[]'.
    Optional 'order' parameter (e.g. JSON array '[0, 2, 1]').
    """
    try:
        uploaded_files = request.files.getlist('files') or request.files.getlist('files[]')
        
        if not uploaded_files or len(uploaded_files) == 0:
            # Check if files were uploaded with individual keys
            uploaded_files = [f for f in request.files.values()]

        if len(uploaded_files) < 2:
            return jsonify({
                "error": "At least two PDF files are required for merging.",
                "code": "INSUFFICIENT_FILES"
            }), 400

        # Validate all uploaded files
        temp_paths = []
        for file_obj in uploaded_files:
            is_valid, err_msg = validate_file(file_obj, file_obj.filename)
            if not is_valid:
                # Cleanup any saved files before raising error
                for p in temp_paths:
                    if os.path.exists(p):
                        os.remove(p)
                return jsonify({"error": f"File '{file_obj.filename}': {err_msg}", "code": "INVALID_FILE"}), 400

            temp_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="upload_merge")
            file_obj.save(temp_path)
            temp_paths.append(temp_path)

        # Parse custom file order if specified
        order_param = request.form.get('order')
        ordered_paths = temp_paths
        if order_param:
            try:
                order_indices = json.loads(order_param)
                if isinstance(order_indices, list) and all(isinstance(i, int) for i in order_indices):
                    if len(order_indices) == len(temp_paths) and sorted(order_indices) == list(range(len(temp_paths))):
                        ordered_paths = [temp_paths[i] for i in order_indices]
            except Exception as e:
                logger.warning(f"Could not parse custom order array '{order_param}': {e}")

        # Perform PDF merge
        writer = PdfWriter()
        total_pages = 0

        for path in ordered_paths:
            try:
                reader = PdfReader(path)
                for page in reader.pages:
                    writer.add_page(page)
                total_pages += len(reader.pages)
            except Exception as e:
                logger.error(f"Error reading PDF file {path}: {e}")
                # Cleanup
                for p in temp_paths:
                    if os.path.exists(p):
                        os.remove(p)
                return jsonify({
                    "error": f"Corrupted or invalid PDF structure in uploaded file.",
                    "code": "PDF_READ_ERROR"
                }), 400

        # Write merged PDF to output processed folder
        out_path, out_filename = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="merged", extension="pdf")
        with open(out_path, 'wb') as f:
            writer.write(f)
        writer.close()

        # Cleanup upload temp files
        for p in temp_paths:
            if os.path.exists(p):
                os.remove(p)

        file_size = os.path.getsize(out_path)
        logger.info(f"Successfully merged {len(uploaded_files)} PDFs into {out_filename} ({total_pages} pages, {file_size} bytes)")

        return jsonify({
            "message": "PDFs merged successfully",
            "filename": out_filename,
            "download_url": f"/api/download/{out_filename}",
            "total_pages": total_pages,
            "size_bytes": file_size
        }), 200

    except Exception as e:
        logger.exception("Unexpected error in /api/merge")
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
