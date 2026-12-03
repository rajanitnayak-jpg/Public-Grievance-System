from flask import Flask, request, jsonify, session
from flask_cors import CORS
from database import get_connection
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash
from psycopg2.extras import RealDictCursor
from functools import wraps
from dotenv import load_dotenv
from pathlib import Path
import os
import uuid

# Load environment variables
load_dotenv(Path(__file__).with_name(".env"), override=True)

app = Flask(__name__)

# Secret key
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing")

# Environment
IS_PRODUCTION = os.getenv("RENDER") == "true"

# CORS
CORS(app, supports_credentials=True)

# Session settings
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = (
    "None" if IS_PRODUCTION else "Lax"
)
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION

# Upload settings
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.config["UPLOAD_FOLDER"] = os.path.join(
    BASE_DIR, "uploads"
)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}


def allowed_file(filename):
    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# Admin authentication decorator
def admin_required(function):

    @wraps(function)
    def wrapper(*args, **kwargs):

        if not session.get("admin_logged_in"):
            return jsonify({"error": "Admin login required"}), 401

        return function(*args, **kwargs)

    return wrapper


# Create PostgreSQL table
def init_db():

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS complaints (
                id BIGSERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                category VARCHAR(255) NOT NULL,
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                status VARCHAR(30) NOT NULL DEFAULT 'Pending',
                photo VARCHAR(255)
            )
        """)

        db.commit()

    finally:
        cursor.close()
        db.close()


init_db()


# 1. Home route
@app.route("/")
def home():
    return "Public Grievance Backend is Running!"


# 2. Admin Login
@app.route("/admin/login", methods=["POST"])
def admin_login():

    data = request.get_json(silent=True) or {}

    username = data.get("username", "")
    password = data.get("password", "")

    admin_username = os.getenv("ADMIN_USERNAME")
    password_hash = os.getenv("ADMIN_PASSWORD_HASH")

    if not admin_username or not password_hash:
        return jsonify({
            "error": "Admin credentials not configured"
        }), 500

    if (
        username != admin_username or
        not check_password_hash(password_hash, password)
    ):
        return jsonify({
            "error": "Invalid username or password"
        }), 401

    session.clear()
    session["admin_logged_in"] = True

    return jsonify({
        "message": "Admin login successful"
    }), 200


# 3. Check Admin Login
@app.route("/admin/check", methods=["GET"])
def check_admin():

    if session.get("admin_logged_in"):
        return jsonify({"logged_in": True}), 200

    return jsonify({"logged_in": False}), 401


# 4. Admin Logout
@app.route("/admin/logout", methods=["POST"])
def admin_logout():

    session.clear()

    return jsonify({
        "message": "Admin logged out successfully"
    }), 200


# 5. Submit complaint
@app.route("/complaints", methods=["POST"])
def submit_complaint():

    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()

    if not all([name, category, description, location]):
        return jsonify({"error": "All fields are required"}), 400

    photo_name = None
    file = request.files.get("photo")

    if file and file.filename:

        if not allowed_file(file.filename):
            return jsonify({"error": "Invalid photo format"}), 400

        original_name = secure_filename(file.filename)
        extension = os.path.splitext(original_name)[1].lower()

        photo_name = uuid.uuid4().hex + extension

        file.save(
            os.path.join(app.config["UPLOAD_FOLDER"], photo_name)
        )

    db = get_connection()
    cursor = db.cursor()

    try:

        cursor.execute("""
            INSERT INTO complaints
            (name, category, description, location, photo)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id
        """, (
            name, category, description, location, photo_name
        ))

        complaint_id = cursor.fetchone()[0]
        db.commit()

    except Exception:

        db.rollback()
        raise

    finally:

        cursor.close()
        db.close()

    return jsonify({
        "message": "Complaint submitted successfully",
        "complaint_id": complaint_id
    }), 201


# 6. View all complaints (Admin only)
@app.route("/complaints", methods=["GET"])
@admin_required
def get_complaints():

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:

        cursor.execute(
            "SELECT * FROM complaints ORDER BY id DESC"
        )

        complaints = cursor.fetchall()

    finally:

        cursor.close()
        db.close()

    return jsonify([dict(row) for row in complaints])


# 7. Track a complaint (Public)
@app.route("/complaints/<int:complaint_id>", methods=["GET"])
def track_complaint(complaint_id):

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:

        cursor.execute(
            "SELECT * FROM complaints WHERE id = %s",
            (complaint_id,)
        )

        complaint = cursor.fetchone()

    finally:

        cursor.close()
        db.close()

    if complaint is None:
        return jsonify({"error": "Complaint not found"}), 404

    return jsonify(dict(complaint))


# 8. Update complaint status (Admin only)
@app.route("/complaints/<int:complaint_id>", methods=["PATCH"])
@admin_required
def update_status(complaint_id):

    data = request.get_json(silent=True) or {}
    status = data.get("status")

    allowed_statuses = [
        "Pending", "In Progress", "Resolved"
    ]

    if status not in allowed_statuses:
        return jsonify({"error": "Invalid status"}), 400

    db = get_connection()
    cursor = db.cursor()

    try:

        cursor.execute("""
            UPDATE complaints
            SET status = %s
            WHERE id = %s
        """, (status, complaint_id))

        updated = cursor.rowcount
        db.commit()

    except Exception:

        db.rollback()
        raise

    finally:

        cursor.close()
        db.close()

    if updated == 0:
        return jsonify({"error": "Complaint not found"}), 404

    return jsonify({
        "message": "Status updated successfully"
    })


# Run application
if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )