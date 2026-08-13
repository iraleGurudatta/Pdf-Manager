import os
import logging
from flask import Blueprint, request, jsonify, current_app
from pypdf import PdfReader, PdfWriter
from utils.pdf_utils import validate_file, get_temp_filepath, parse_page_range, create_zip_archive

logger = logging.getLogger(__name__)
split_bp = Blueprint('split', __name__)

@split_bp.route('/api/split', methods=['POST'])
def split_pdf():
    """
    POST /api/split
    Form parameters:
      - file: PDF file
      - mode: 'all' | 'range' | 'every-n'
      - range: page range string (used if mode=='range', e.g. '1-3, 5, 7-9')
      - n: integer (used if mode=='every-n', e.g. 2)
    """
    temp_path = None
    generated_files = []
    
    try:
        file_obj = request.files.get('file')
        if not file_obj:
            return jsonify({"error": "No PDF file provided under key 'file'.", "code": "MISSING_FILE"}), 400

        is_valid, err_msg = validate_file(file_obj, file_obj.filename)
        if not is_valid:
            return jsonify({"error": err_msg, "code": "INVALID_FILE"}), 400

        mode = request.form.get('mode', 'all').lower()

        # Save uploaded PDF to temp
        temp_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="upload_split")
        file_obj.save(temp_path)

        reader = PdfReader(temp_path)
        total_pages = len(reader.pages)

        if total_pages == 0:
            os.remove(temp_path)
            return jsonify({"error": "Uploaded PDF contains no pages.", "code": "EMPTY_PDF"}), 400

        if mode == 'all':
            # Create a separate PDF for every single page
            archive_map = {}
            for i in range(total_pages):
                writer = PdfWriter()
                writer.add_page(reader.pages[i])
                page_path, page_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix=f"page_{i+1}", extension="pdf")
                with open(page_path, 'wb') as out_f:
                    writer.write(out_f)
                writer.close()
                generated_files.append(page_path)
                archive_map[f"page_{i+1}.pdf"] = page_path

            # Zip the single page PDFs
            zip_path, zip_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="split_all", extension="zip")
            create_zip_archive(archive_map, zip_path)
            
            # Cleanup intermediate page PDFs
            for p in generated_files:
                if os.path.exists(p):
                    os.remove(p)
            os.remove(temp_path)

            file_size = os.path.getsize(zip_path)
            return jsonify({
                "message": f"Successfully split into {total_pages} individual pages.",
                "filename": zip_fname,
                "download_url": f"/api/download/{zip_fname}",
                "result_type": "zip",
                "page_count": total_pages,
                "size_bytes": file_size
            }), 200

        elif mode == 'range':
            range_str = request.form.get('range', '')
            selected_indices = parse_page_range(range_str, total_pages)

            if not selected_indices:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)
                return jsonify({
                    "error": f"Invalid or out-of-bounds page range '{range_str}' for document with {total_pages} pages.",
                    "code": "INVALID_RANGE"
                }), 400

            writer = PdfWriter()
            for idx in selected_indices:
                writer.add_page(reader.pages[idx])

            out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="split_range", extension="pdf")
            with open(out_path, 'wb') as out_f:
                writer.write(out_f)
            writer.close()
            os.remove(temp_path)

            file_size = os.path.getsize(out_path)
            return jsonify({
                "message": f"Extracted {len(selected_indices)} pages according to range '{range_str}'.",
                "filename": out_fname,
                "download_url": f"/api/download/{out_fname}",
                "result_type": "pdf",
                "extracted_pages": len(selected_indices),
                "size_bytes": file_size
            }), 200

        elif mode == 'every-n':
            try:
                n = int(request.form.get('n', 1))
                if n <= 0:
                    raise ValueError("n must be positive")
            except ValueError:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)
                return jsonify({"error": "Parameter 'n' must be a positive integer.", "code": "INVALID_PARAM"}), 400

            chunks = [range(i, min(i + n, total_pages)) for i in range(0, total_pages, n)]
            
            if len(chunks) == 1:
                # Single chunk created
                writer = PdfWriter()
                for idx in chunks[0]:
                    writer.add_page(reader.pages[idx])
                out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="split_chunk", extension="pdf")
                with open(out_path, 'wb') as out_f:
                    writer.write(out_f)
                writer.close()
                os.remove(temp_path)

                file_size = os.path.getsize(out_path)
                return jsonify({
                    "message": f"Split document into 1 section of {total_pages} pages.",
                    "filename": out_fname,
                    "download_url": f"/api/download/{out_fname}",
                    "result_type": "pdf",
                    "size_bytes": file_size
                }), 200
            else:
                archive_map = {}
                for chunk_idx, page_indices in enumerate(chunks):
                    writer = PdfWriter()
                    for idx in page_indices:
                        writer.add_page(reader.pages[idx])
                    part_path, part_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix=f"part_{chunk_idx+1}", extension="pdf")
                    with open(part_path, 'wb') as out_f:
                        writer.write(out_f)
                    writer.close()
                    generated_files.append(part_path)
                    archive_map[f"part_{chunk_idx+1}_pages_{page_indices[0]+1}-{page_indices[-1]+1}.pdf"] = part_path

                zip_path, zip_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix=f"split_every_{n}", extension="zip")
                create_zip_archive(archive_map, zip_path)
                
                # Cleanup parts
                for p in generated_files:
                    if os.path.exists(p):
                        os.remove(p)
                os.remove(temp_path)

                file_size = os.path.getsize(zip_path)
                return jsonify({
                    "message": f"Split document into {len(chunks)} parts (every {n} pages).",
                    "filename": zip_fname,
                    "download_url": f"/api/download/{zip_fname}",
                    "result_type": "zip",
                    "part_count": len(chunks),
                    "size_bytes": file_size
                }), 200

        else:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
            return jsonify({"error": f"Unsupported split mode '{mode}'. Use 'all', 'range', or 'every-n'.", "code": "INVALID_MODE"}), 400

    except Exception as e:
        logger.exception("Unexpected error in /api/split")
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        for p in generated_files:
            if os.path.exists(p):
                os.remove(p)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
