import os
import time
import uuid
import zipfile
import logging
import threading
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)

ALLOWED_PDF_EXTENSIONS = {'pdf'}
ALLOWED_CONVERT_EXTENSIONS = {'pdf', 'docx', 'png', 'jpg', 'jpeg', 'webp'}
MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25MB

def allowed_file(filename, allowed_extensions=ALLOWED_PDF_EXTENSIONS):
    """Check if the uploaded file has an allowed extension."""
    if not filename or '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in allowed_extensions

def get_file_size(file_obj):
    """Retrieve length of file object without consuming it permanently."""
    file_obj.seek(0, os.SEEK_END)
    size = file_obj.tell()
    file_obj.seek(0)
    return size

def validate_file(file_obj, filename, allowed_extensions=ALLOWED_PDF_EXTENSIONS, max_size=MAX_FILE_SIZE_BYTES):
    """Validate both file extension and size. Returns (is_valid, error_message)."""
    if not file_obj or not filename or filename.strip() == '':
        return False, "No file uploaded or invalid file name."
    
    if not allowed_file(filename, allowed_extensions):
        exts = ", ".join(sorted(allowed_extensions))
        return False, f"File extension not allowed. Must be one of: {exts}"
    
    size = get_file_size(file_obj)
    if size == 0:
        return False, "Uploaded file is empty."
    if size > max_size:
        return False, f"File size exceeds maximum allowed limit of {max_size // (1024 * 1024)}MB."
    
    return True, None

def get_temp_filepath(directory, prefix="file", extension="pdf"):
    """Generate a unique filepath in the given directory."""
    os.makedirs(directory, exist_ok=True)
    unique_id = uuid.uuid4().hex[:12]
    filename = f"{prefix}_{unique_id}.{extension.lstrip('.')}"
    return os.path.join(directory, filename), filename

def parse_page_range(range_str, max_pages):
    """
    Parse range string like '1-3, 5, 7-9' into a 0-indexed list of page numbers.
    Caps page numbers at max_pages - 1.
    """
    if not range_str or range_str.strip().lower() in ['all', '*']:
        return list(range(max_pages))
    
    pages = set()
    parts = range_str.split(',')
    
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if '-' in part:
            try:
                start_str, end_str = part.split('-', 1)
                start = int(start_str.strip())
                end = int(end_str.strip())
                # Convert 1-based indexing to 0-based
                for p in range(start, end + 1):
                    idx = p - 1
                    if 0 <= idx < max_pages:
                        pages.add(idx)
            except ValueError:
                logger.warning(f"Invalid sub-range expression: '{part}'")
        else:
            try:
                p = int(part)
                idx = p - 1
                if 0 <= idx < max_pages:
                    pages.add(idx)
            except ValueError:
                logger.warning(f"Invalid page number expression: '{part}'")
                
    return sorted(list(pages))

def create_zip_archive(files_dict, output_zip_path):
    """
    Creates a zip archive from a dictionary mapping archive_name -> file_path.
    """
    with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for arcname, filepath in files_dict.items():
            if os.path.exists(filepath):
                zipf.write(filepath, arcname)
    return output_zip_path

def cleanup_old_files(directories, ttl_minutes=30):
    """Deletes files in directories that are older than ttl_minutes."""
    cutoff = time.time() - (ttl_minutes * 60)
    cleaned_count = 0
    
    for d in directories:
        if not os.path.exists(d):
            continue
        for fname in os.listdir(d):
            fpath = os.path.join(d, fname)
            if os.path.isfile(fpath):
                try:
                    if os.path.getmtime(fpath) < cutoff:
                        os.remove(fpath)
                        cleaned_count += 1
                except Exception as e:
                    logger.error(f"Error removing old file {fpath}: {e}")
                    
    if cleaned_count > 0:
        logger.info(f"Cleaned up {cleaned_count} expired temp files.")
    return cleaned_count

def start_cleanup_daemon(directories, interval_seconds=300, ttl_minutes=30):
    """Starts a background daemon thread that periodically runs temp file cleanup."""
    def worker():
        while True:
            try:
                cleanup_old_files(directories, ttl_minutes=ttl_minutes)
            except Exception as e:
                logger.error(f"Background cleanup task exception: {e}")
            time.sleep(interval_seconds)
            
    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    logger.info("Started background TTL file cleanup daemon thread.")
    return thread
