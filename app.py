from flask import Flask, request, jsonify, session
from flask_cors import CORS
from database import get_connection
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
from psycopg2.extras import RealDictCursor
from functools import wraps
from dotenv import load_dotenv
from pathlib import Path
import os
import uuid
import re

load_dotenv(Path(__file__).with_name(".env"), override=True)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing")

IS_PRODUCTION = os.getenv("RENDER") == "true"

CORS(app, supports_credentials=True, origins=["http://127.0.0.1:5500"])

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "None" if IS_PRODUCTION else "Lax"
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}


def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


# Authentication decorators

def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return jsonify({"error": "Admin login required"}), 401
        return function(*args, **kwargs)
    return wrapper


def citizen_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Citizen login required"}), 401
        return function(*args, **kwargs)
    return wrapper


# Database initialization

def init_db():
    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id BIGSERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL,
                email VARCHAR(255) UNIQUE NOT NULL,
                phone VARCHAR(20) UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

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

        # Safe migration: keeps existing complaint records
        cursor.execute("""
            ALTER TABLE complaints
            ADD COLUMN IF NOT EXISTS user_id BIGINT
            REFERENCES users(id)
        """)

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


init_db()


# Home

@app.route("/")
def home():
    return "Public Grievance Backend is Running!"


# Citizen Registration

@app.route("/auth/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    phone = data.get("phone", "").strip()
    password = data.get("password", "")

    if not all([name, email, phone, password]):
        return jsonify({"error": "All fields are required"}), 400

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"error": "Invalid email address"}), 400

    if not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone):
        return jsonify({"error": "Enter a valid Indian mobile number"}), 400

    if len(password) < 8:
        return jsonify({"error": "Password must contain at least 8 characters"}), 400

    password_hash = generate_password_hash(password)

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            INSERT INTO users (name, email, phone, password_hash)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """, (name, email, phone, password_hash))

        user_id = cursor.fetchone()[0]
        db.commit()

        return jsonify({
            "message": "Registration successful",
            "user_id": user_id
        }), 201

    except Exception as error:
        db.rollback()

        if getattr(error, "pgcode", None) == "23505":
            return jsonify({
                "error": "Email or phone number already registered"
            }), 409

        raise

    finally:
        cursor.close()
        db.close()


# Citizen Email Login

@app.route("/auth/login", methods=["POST"])
def citizen_login():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT id, name, email, phone, password_hash
            FROM users
            WHERE email = %s
        """, (email,))

        user = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password"}), 401

    session.clear()
    session["user_id"] = user["id"]

    return jsonify({
        "message": "Login successful",
        "user": {
            "id": user["id"],
            "name": user["name"],
            "email": user["email"],
            "phone": user["phone"]
        }
    }), 200


# Citizen Logout

@app.route("/auth/logout", methods=["POST"])
@citizen_required
def citizen_logout():
    session.clear()

    return jsonify({
        "message": "Logged out successfully"
    }), 200


# Citizen Profile

@app.route("/auth/profile", methods=["GET"])
@citizen_required
def get_profile():
    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT id, name, email, phone, created_at
            FROM users
            WHERE id = %s
        """, (session["user_id"],))

        user = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not user:
        return jsonify({"error": "User not found"}), 404

    return jsonify(dict(user)), 200


# Update Citizen Profile

@app.route("/auth/profile", methods=["PATCH"])
@citizen_required
def update_profile():
    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    phone = data.get("phone", "").strip()

    if not name or not phone:
        return jsonify({"error": "Name and phone are required"}), 400

    if not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone):
        return jsonify({"error": "Invalid mobile number"}), 400

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            UPDATE users
            SET name = %s, phone = %s
            WHERE id = %s
        """, (name, phone, session["user_id"]))

        if cursor.rowcount == 0:
            db.rollback()
            return jsonify({"error": "User not found"}), 404

        db.commit()

    except Exception as error:
        db.rollback()

        if getattr(error, "pgcode", None) == "23505":
            return jsonify({"error": "Phone number already registered"}), 409

        raise

    finally:
        cursor.close()
        db.close()

    return jsonify({"message": "Profile updated successfully"}), 200


# My Complaints

@app.route("/my-complaints", methods=["GET"])
@citizen_required
def my_complaints():
    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT id, name, category, description,
                   location, status, photo
            FROM complaints
            WHERE user_id = %s
            ORDER BY id DESC
        """, (session["user_id"],))

        complaints = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in complaints]), 200


# Admin Login

@app.route("/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True) or {}

    username = data.get("username", "")
    password = data.get("password", "")

    admin_username = os.getenv("ADMIN_USERNAME")
    password_hash = os.getenv("ADMIN_PASSWORD_HASH")

    if not admin_username or not password_hash:
        return jsonify({"error": "Admin credentials not configured"}), 500

    if (
        username != admin_username
        or not check_password_hash(password_hash, password)
    ):
        return jsonify({"error": "Invalid username or password"}), 401

    session.clear()
    session["admin_logged_in"] = True

    return jsonify({"message": "Admin login successful"}), 200


@app.route("/admin/check", methods=["GET"])
def check_admin():
    if session.get("admin_logged_in"):
        return jsonify({"logged_in": True}), 200

    return jsonify({"logged_in": False}), 401


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.clear()
    return jsonify({"message": "Admin logged out successfully"}), 200


# Submit Complaint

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

        file.save(os.path.join(app.config["UPLOAD_FOLDER"], photo_name))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            INSERT INTO complaints
            (name, category, description, location, photo, user_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            name,
            category,
            description,
            location,
            photo_name,
            session.get("user_id")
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


# Admin: View All Complaints

@app.route("/complaints", methods=["GET"])
@admin_required
def get_complaints():
    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("SELECT * FROM complaints ORDER BY id DESC")
        complaints = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in complaints])


# Public Complaint Tracking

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


# Admin: Update Complaint Status

@app.route("/complaints/<int:complaint_id>", methods=["PATCH"])
@admin_required
def update_status(complaint_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")

    allowed_statuses = ["Pending", "In Progress", "Resolved"]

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

    return jsonify({"message": "Status updated successfully"}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
