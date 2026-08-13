import os
import time
import logging
from flask import Flask, render_template, send_from_directory, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

# Import utilities
from utils.pdf_utils import start_cleanup_daemon, cleanup_old_files

# Import routes
from routes.merge import merge_bp
from routes.split import split_bp
from routes.compress import compress_bp
from routes.convert import convert_bp
from routes.watermark import watermark_bp
from routes.edit_text import edit_text_bp
from routes.extract_text import extract_text_bp

# Load environment variables
load_dotenv()

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s in %(module)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Paths setup
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
PROCESSED_FOLDER = os.path.join(BASE_DIR, 'processed')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(PROCESSED_FOLDER, exist_ok=True)

# Initialize Flask app
app = Flask(__name__, template_folder='templates', static_folder='static')
CORS(app)

# Configuration
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['PROCESSED_FOLDER'] = PROCESSED_FOLDER
app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_CONTENT_LENGTH', 26214400)) # 25 MB default
app.config['TEMP_TTL_MINUTES'] = int(os.getenv('TEMP_TTL_MINUTES', 30))

# Register Blueprints
app.register_blueprint(merge_bp)
app.register_blueprint(split_bp)
app.register_blueprint(compress_bp)
app.register_blueprint(convert_bp)
app.register_blueprint(watermark_bp)
app.register_blueprint(edit_text_bp)
app.register_blueprint(extract_text_bp)

# Start background cleanup daemon
start_cleanup_daemon(
    directories=[UPLOAD_FOLDER, PROCESSED_FOLDER],
    interval_seconds=300,
    ttl_minutes=app.config['TEMP_TTL_MINUTES']
)

@app.route('/')
def index():
    """Render single page frontend web application."""
    return render_template('index.html')

@app.route('/api/health', methods=['GET'])
def health_check():
    """GET /api/health - Returns system health, configuration, and disk usage."""
    try:
        upload_count = len(os.listdir(UPLOAD_FOLDER))
        processed_count = len(os.listdir(PROCESSED_FOLDER))
        
        return jsonify({
            "status": "ok",
            "service": "PDF Management Microservice",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "config": {
                "max_content_length_mb": app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024),
                "temp_ttl_minutes": app.config['TEMP_TTL_MINUTES']
            },
            "stats": {
                "temp_uploads_count": upload_count,
                "processed_files_count": processed_count
            }
        }), 200
    except Exception as e:
        logger.error(f"Health check exception: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500

@app.route('/api/download/<filename>', methods=['GET'])
def download_file(filename):
    """GET /api/download/<filename> - Serves processed output file from /processed."""
    try:
        # Sanitize filename to prevent directory traversal
        safe_name = os.path.basename(filename)
        file_path = os.path.join(PROCESSED_FOLDER, safe_name)
        
        if not os.path.exists(file_path):
            return jsonify({
                "error": f"File '{safe_name}' has expired or was not found.",
                "code": "FILE_NOT_FOUND"
            }), 404

        return send_from_directory(
            PROCESSED_FOLDER,
            safe_name,
            as_attachment=True,
            download_name=safe_name
        )
    except Exception as e:
        logger.error(f"Download route error for file '{filename}': {e}")
        return jsonify({"error": str(e), "code": "DOWNLOAD_ERROR"}), 500

@app.errorhandler(413)
def request_entity_too_large(error):
    return jsonify({
        "error": f"Uploaded payload exceeds maximum size limit of {app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)}MB.",
        "code": "FILE_TOO_LARGE"
    }), 413

@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Resource not found", "code": "NOT_FOUND"}), 404

@app.errorhandler(500)
def server_error(error):
    return jsonify({"error": "Internal server error occurred", "code": "INTERNAL_SERVER_ERROR"}), 500

if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    host = os.getenv('HOST', '0.0.0.0')
    logger.info(f"Starting PDF Management Microservice on http://{host}:{port}")
    app.run(host=host, port=port, debug=True, use_reloader=False)
