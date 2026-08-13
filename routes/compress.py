import os
import io
import logging
from flask import Blueprint, request, jsonify, current_app, make_response
from pypdf import PdfReader, PdfWriter
from PIL import Image
from utils.pdf_utils import validate_file, get_temp_filepath

logger = logging.getLogger(__name__)
compress_bp = Blueprint('compress', __name__)

def compress_image_stream(image_obj, target_quality=60, max_dimension=1200):
    """Downsample and re-compress a PIL image object into JPEG bytes."""
    try:
        img = image_obj
        if img.mode in ('RGBA', 'P', 'LA'):
            img = img.convert('RGB')
        
        # Resize if width or height exceeds max_dimension
        w, h = img.size
        if max(w, h) > max_dimension:
            ratio = max_dimension / float(max(w, h))
            new_size = (int(w * ratio), int(h * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        output_buffer = io.BytesIO()
        img.save(output_buffer, format='JPEG', quality=target_quality, optimize=True)
        return output_buffer.getvalue()
    except Exception as e:
        logger.warning(f"Failed to compress embedded image stream: {e}")
        return None

@compress_bp.route('/api/compress', methods=['POST'])
def compress_pdf():
    """
    POST /api/compress
    Form parameters:
      - file: PDF file
      - quality: 'low' | 'medium' | 'high' (defines compression level)
    """
    temp_path = None
    try:
        file_obj = request.files.get('file')
        if not file_obj:
            return jsonify({"error": "No PDF file provided under key 'file'.", "code": "MISSING_FILE"}), 400

        is_valid, err_msg = validate_file(file_obj, file_obj.filename)
        if not is_valid:
            return jsonify({"error": err_msg, "code": "INVALID_FILE"}), 400

        quality = request.form.get('quality', 'medium').lower()
        
        # Quality presets
        if quality == 'high':
            img_quality = 40
            max_dim = 800
        elif quality == 'low':
            img_quality = 80
            max_dim = 1600
        else: # medium
            quality = 'medium'
            img_quality = 60
            max_dim = 1200

        temp_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="upload_compress")
        file_obj.save(temp_path)
        original_size = os.path.getsize(temp_path)

        reader = PdfReader(temp_path)
        writer = PdfWriter()

        # Copy pages and attempt image stream compression
        for page in reader.pages:
            # Compress image elements on the page if present
            try:
                for img_filename, img_obj in page.images.items():
                    try:
                        pil_img = Image.open(io.BytesIO(img_obj.data))
                        compressed_data = compress_image_stream(pil_img, target_quality=img_quality, max_dimension=max_dim)
                        if compressed_data and len(compressed_data) < len(img_obj.data):
                            img_obj.replace(compressed_data)
                    except Exception as img_err:
                        logger.debug(f"Image optimization skipped for {img_filename}: {img_err}")
            except Exception as page_img_err:
                logger.debug(f"Page image extraction skipped: {page_img_err}")

            writer.add_page(page)

        # Enable stream compression and remove unused objects
        for page in writer.pages:
            page.compress_content_streams()

        out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix=f"compressed_{quality}", extension="pdf")
        with open(out_path, 'wb') as out_f:
            writer.write(out_f)
        writer.close()
        os.remove(temp_path)

        compressed_size = os.path.getsize(out_path)
        
        # Calculate compression statistics
        if original_size > 0:
            savings_percent = round(((original_size - compressed_size) / float(original_size)) * 100.0, 2)
            ratio = round(float(original_size) / float(compressed_size if compressed_size > 0 else 1), 2)
        else:
            savings_percent = 0.0
            ratio = 1.0

        resp_data = {
            "message": "PDF compression completed successfully.",
            "filename": out_fname,
            "download_url": f"/api/download/{out_fname}",
            "quality_level": quality,
            "original_size_bytes": original_size,
            "compressed_size_bytes": compressed_size,
            "savings_percent": savings_percent,
            "compression_ratio": ratio
        }

        response = make_response(jsonify(resp_data), 200)
        response.headers['X-Original-Size'] = str(original_size)
        response.headers['X-Compressed-Size'] = str(compressed_size)
        response.headers['X-Compression-Ratio'] = str(ratio)
        response.headers['X-Savings-Percent'] = f"{savings_percent}%"

        return response

    except Exception as e:
        logger.exception("Unexpected error in /api/compress")
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
