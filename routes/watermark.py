import os
import io
import math
import logging
from flask import Blueprint, request, jsonify, current_app
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from PIL import Image

from utils.pdf_utils import validate_file, get_temp_filepath, parse_page_range

logger = logging.getLogger(__name__)
watermark_bp = Blueprint('watermark', __name__)

def create_text_watermark_overlay(width, height, text, font_size=36, color_hex="#FF0000", opacity=0.3, rotation=45, position="center"):
    """Generates a PDF byte buffer containing the text watermark overlay."""
    packet = io.BytesIO()
    can = canvas.Canvas(packet, pagesize=(width, height))
    can.saveState()

    try:
        c = HexColor(color_hex)
        can.setFillColor(c, alpha=float(opacity))
    except Exception as hex_err:
        logger.warning(f"Invalid color hex '{color_hex}': {hex_err}")
        can.setFillColorRGB(1, 0, 0, float(opacity))

    can.setFont("Helvetica-Bold", font_size)

    if position == "tiled":
        step_x = max(150, int(font_size * 6))
        step_y = max(100, int(font_size * 3))
        for x in range(0, int(width) + step_x, step_x):
            for y in range(0, int(height) + step_y, step_y):
                can.saveState()
                can.translate(x, y)
                can.rotate(rotation)
                can.drawCentredString(0, 0, text)
                can.restoreState()
    else:
        # Determine anchor coordinates
        if position == "top-left":
            x, y = 100, height - 100
        elif position == "top-right":
            x, y = width - 100, height - 100
        elif position == "bottom-left":
            x, y = 100, 100
        elif position == "bottom-right":
            x, y = width - 100, 100
        else: # center
            x, y = width / 2.0, height / 2.0

        can.translate(x, y)
        can.rotate(rotation)
        can.drawCentredString(0, 0, text)

    can.restoreState()
    can.save()
    packet.seek(0)
    return packet

def create_image_watermark_overlay(width, height, image_path, scale=0.5, opacity=0.3, position="center"):
    """Generates a PDF byte buffer containing the image watermark overlay."""
    packet = io.BytesIO()
    can = canvas.Canvas(packet, pagesize=(width, height))
    can.saveState()

    can.setFillAlpha(float(opacity))
    
    with Image.open(image_path) as img:
        img_w, img_h = img.size

    # Calculate scaled dimensions maintaining aspect ratio
    max_w = width * float(scale)
    max_h = height * float(scale)
    ratio = min(max_w / float(img_w), max_h / float(img_h))
    draw_w = img_w * ratio
    draw_h = img_h * ratio

    if position == "top-left":
        x = 20
        y = height - draw_h - 20
    elif position == "top-right":
        x = width - draw_w - 20
        y = height - draw_h - 20
    elif position == "bottom-left":
        x = 20
        y = 20
    elif position == "bottom-right":
        x = width - draw_w - 20
        y = 20
    else: # center
        x = (width - draw_w) / 2.0
        y = (height - draw_h) / 2.0

    can.drawImage(image_path, x, y, width=draw_w, height=draw_h, mask='auto')
    can.restoreState()
    can.save()
    packet.seek(0)
    return packet

@watermark_bp.route('/api/watermark', methods=['POST'])
def watermark_pdf():
    """
    POST /api/watermark
    Form parameters:
      - file: PDF file
      - type: 'text' | 'image'
      - text: watermark text (if type == 'text')
      - font_size: float (default 36)
      - color: hex string (default '#FF0000')
      - opacity: float (0.1 to 1.0, default 0.3)
      - rotation: float degrees (default 45)
      - position: 'center' | 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right' | 'tiled'
      - watermark_image: image file (if type == 'image')
      - scale: float (default 0.5)
      - pages: page range string (default 'all')
    """
    temp_paths = []
    try:
        file_obj = request.files.get('file')
        if not file_obj:
            return jsonify({"error": "No PDF file uploaded under key 'file'.", "code": "MISSING_FILE"}), 400

        is_valid, err_msg = validate_file(file_obj, file_obj.filename)
        if not is_valid:
            return jsonify({"error": err_msg, "code": "INVALID_FILE"}), 400

        wm_type = request.form.get('type', 'text').lower()
        pages_str = request.form.get('pages', 'all')
        
        pdf_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="wm_input", extension="pdf")
        file_obj.save(pdf_path)
        temp_paths.append(pdf_path)

        reader = PdfReader(pdf_path)
        total_pages = len(reader.pages)
        if total_pages == 0:
            return jsonify({"error": "Uploaded PDF contains no pages.", "code": "EMPTY_PDF"}), 400

        target_pages = parse_page_range(pages_str, total_pages)

        # Image watermark setup
        wm_image_path = None
        if wm_type == 'image':
            wm_img_file = request.files.get('watermark_image')
            if not wm_img_file:
                return jsonify({"error": "Missing 'watermark_image' file for image watermark.", "code": "MISSING_IMAGE"}), 400
            
            wm_image_path, _ = get_temp_filepath(current_app.config['UPLOAD_FOLDER'], prefix="wm_img", extension="png")
            wm_img_file.save(wm_image_path)
            temp_paths.append(wm_image_path)

        writer = PdfWriter()

        # Process page overlays
        for idx in range(total_pages):
            page = reader.pages[idx]
            if idx in target_pages:
                box = page.mediabox
                p_width = float(box.width)
                p_height = float(box.height)

                if wm_type == 'text':
                    text_val = request.form.get('text', 'WATERMARK')
                    font_size = float(request.form.get('font_size', 36))
                    color_hex = request.form.get('color', '#FF0000')
                    opacity = float(request.form.get('opacity', 0.3))
                    rotation = float(request.form.get('rotation', 45))
                    position = request.form.get('position', 'center')

                    overlay_buf = create_text_watermark_overlay(
                        p_width, p_height, text_val,
                        font_size=font_size, color_hex=color_hex,
                        opacity=opacity, rotation=rotation, position=position
                    )
                else: # image
                    opacity = float(request.form.get('opacity', 0.3))
                    scale = float(request.form.get('scale', 0.5))
                    position = request.form.get('position', 'center')

                    overlay_buf = create_image_watermark_overlay(
                        p_width, p_height, wm_image_path,
                        scale=scale, opacity=opacity, position=position
                    )

                wm_pdf_reader = PdfReader(overlay_buf)
                page.merge_page(wm_pdf_reader.pages[0])

            writer.add_page(page)

        out_path, out_fname = get_temp_filepath(current_app.config['PROCESSED_FOLDER'], prefix="watermarked", extension="pdf")
        with open(out_path, 'wb') as out_f:
            writer.write(out_f)
        writer.close()

        # Clean up temp upload files
        for p in temp_paths:
            if os.path.exists(p):
                os.remove(p)

        file_size = os.path.getsize(out_path)
        return jsonify({
            "message": "Watermark applied successfully.",
            "filename": out_fname,
            "download_url": f"/api/download/{out_fname}",
            "watermarked_pages": len(target_pages),
            "size_bytes": file_size
        }), 200

    except Exception as e:
        logger.exception("Unexpected error in /api/watermark")
        for p in temp_paths:
            if os.path.exists(p):
                os.remove(p)
        return jsonify({"error": str(e), "code": "INTERNAL_SERVER_ERROR"}), 500
