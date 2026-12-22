from flask import Flask, request, jsonify, session
from flask_cors import CORS
from database import get_connection
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash
from psycopg2.extras import RealDictCursor
from functools import wraps
from dotenv import load_dotenv
from pathlib import Path
from difflib import SequenceMatcher
import os
import uuid
import re

# ==========================================
# CONFIGURATION
# ==========================================

load_dotenv(Path(__file__).with_name(".env"), override=True)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing")

IS_PRODUCTION = os.getenv("RENDER") == "true"

# Add your hosted frontend origin to Render's
# CORS_ORIGINS environment variable.
allowed_origins = os.getenv(
    "CORS_ORIGINS",
    "http://127.0.0.1:5500"
).split(",")

CORS(
    app,
    supports_credentials=True,
    origins=[origin.strip() for origin in allowed_origins if origin.strip()]
)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = (
    "None" if IS_PRODUCTION else "Lax"
)
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app.config["UPLOAD_FOLDER"] = os.path.join(
    BASE_DIR, "uploads"
)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def normalize_text(text):
    text = (text or "").lower().strip()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return " ".join(text.split())


# ==========================================
# AUTHENTICATION DECORATORS
# ==========================================

def admin_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return jsonify({
                "error": "Admin login required"
            }), 401

        return function(*args, **kwargs)

    return wrapper


def citizen_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({
                "error": "Citizen login required"
            }), 401

        return function(*args, **kwargs)

    return wrapper


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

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

        cursor.execute("""
            ALTER TABLE complaints
            ADD COLUMN IF NOT EXISTS user_id BIGINT
            REFERENCES users(id)
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS complaint_followers (
                id BIGSERIAL PRIMARY KEY,
                complaint_id BIGINT NOT NULL
                    REFERENCES complaints(id) ON DELETE CASCADE,
                user_id BIGINT NOT NULL
                    REFERENCES users(id) ON DELETE CASCADE,
                followed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (complaint_id, user_id)
            )
        """)

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


init_db()


# ==========================================
# HOME
# ==========================================

@app.route("/")
def home():
    return "Public Grievance Backend is Running!"


# ==========================================
# CITIZEN REGISTRATION
# ==========================================

@app.route("/auth/register", methods=["POST"])
def register():

    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    phone = data.get("phone", "").strip()
    password = data.get("password", "")

    if not all([name, email, phone, password]):
        return jsonify({
            "error": "All fields are required"
        }), 400

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({
            "error": "Invalid email address"
        }), 400

    if not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone):
        return jsonify({
            "error": "Enter a valid Indian mobile number"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must contain at least 8 characters"
        }), 400

    password_hash = generate_password_hash(password)

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            INSERT INTO users
            (name, email, phone, password_hash)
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


# ==========================================
# CITIZEN LOGIN
# ==========================================

@app.route("/auth/login", methods=["POST"])
def citizen_login():

    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({
            "error": "Email and password are required"
        }), 400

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

    if not user or not check_password_hash(
        user["password_hash"], password
    ):
        return jsonify({
            "error": "Invalid email or password"
        }), 401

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


# ==========================================
# CITIZEN LOGOUT
# ==========================================

@app.route("/auth/logout", methods=["POST"])
@citizen_required
def citizen_logout():

    session.clear()

    return jsonify({
        "message": "Logged out successfully"
    }), 200


# ==========================================
# CITIZEN PROFILE
# ==========================================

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
        return jsonify({
            "error": "User not found"
        }), 404

    return jsonify(dict(user)), 200


# ==========================================
# UPDATE CITIZEN PROFILE
# ==========================================

@app.route("/auth/profile", methods=["PATCH"])
@citizen_required
def update_profile():

    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    phone = data.get("phone", "").strip()

    if not name or not phone:
        return jsonify({
            "error": "Name and phone are required"
        }), 400

    if not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone):
        return jsonify({
            "error": "Invalid mobile number"
        }), 400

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
            return jsonify({
                "error": "User not found"
            }), 404

        db.commit()

    except Exception as error:
        db.rollback()

        if getattr(error, "pgcode", None) == "23505":
            return jsonify({
                "error": "Phone number already registered"
            }), 409

        raise

    finally:
        cursor.close()
        db.close()

    return jsonify({
        "message": "Profile updated successfully"
    }), 200


# ==========================================
# MY COMPLAINTS
# ==========================================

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

    return jsonify([
        dict(row) for row in complaints
    ]), 200


# ==========================================
# FOLLOW EXISTING COMPLAINT
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>/follow",
    methods=["POST"]
)
@citizen_required
def follow_complaint(complaint_id):

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT id, category, location, status
            FROM complaints
            WHERE id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

        if not complaint:
            return jsonify({
                "error": "Complaint not found"
            }), 404

        cursor.execute("""
            INSERT INTO complaint_followers
            (complaint_id, user_id)
            VALUES (%s, %s)
            ON CONFLICT (complaint_id, user_id)
            DO NOTHING
            RETURNING id
        """, (complaint_id, session["user_id"]))

        inserted = cursor.fetchone()
        db.commit()

        return jsonify({
            "message": (
                "You are now following this complaint."
                if inserted else
                "You are already following this complaint."
            ),
            "complaint_id": complaint_id,
            "already_following": inserted is None,
            "complaint": dict(complaint)
        }), 200

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


# ==========================================
# UNFOLLOW COMPLAINT
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>/follow",
    methods=["DELETE"]
)
@citizen_required
def unfollow_complaint(complaint_id):

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            DELETE FROM complaint_followers
            WHERE complaint_id = %s
            AND user_id = %s
        """, (complaint_id, session["user_id"]))

        deleted = cursor.rowcount
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()

    if deleted == 0:
        return jsonify({
            "message": "You were not following this complaint."
        }), 404

    return jsonify({
        "message": "You unfollowed this complaint successfully.",
        "complaint_id": complaint_id
    }), 200


# ==========================================
# VIEW FOLLOWED COMPLAINTS
# ==========================================

@app.route("/followed-complaints", methods=["GET"])
@citizen_required
def get_followed_complaints():

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT
                c.id,
                c.category,
                c.description,
                c.location,
                c.status,
                c.photo,
                cf.followed_at
            FROM complaint_followers cf
            JOIN complaints c
                ON cf.complaint_id = c.id
            WHERE cf.user_id = %s
            ORDER BY cf.followed_at DESC
        """, (session["user_id"],))

        complaints = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([
        dict(row) for row in complaints
    ]), 200

# ==========================================
# ADMIN LOGIN
# ==========================================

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
        username != admin_username
        or not check_password_hash(password_hash, password)
    ):
        return jsonify({
            "error": "Invalid username or password"
        }), 401

    session.clear()
    session["admin_logged_in"] = True

    return jsonify({
        "message": "Admin login successful"
    }), 200


# ==========================================
# ADMIN SESSION CHECK
# ==========================================

@app.route("/admin/check", methods=["GET"])
def check_admin():

    if session.get("admin_logged_in"):
        return jsonify({
            "logged_in": True
        }), 200

    return jsonify({
        "logged_in": False
    }), 401


# ==========================================
# ADMIN LOGOUT
# ==========================================

@app.route("/admin/logout", methods=["POST"])
def admin_logout():

    session.clear()

    return jsonify({
        "message": "Admin logged out successfully"
    }), 200


# ==========================================
# SUBMIT COMPLAINT
# WITH DUPLICATE DETECTION
# ==========================================

@app.route("/complaints", methods=["POST"])
@citizen_required
def submit_complaint():

    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()

    if not all([
        name,
        category,
        description,
        location
    ]):
        return jsonify({
            "error": "All fields are required"
        }), 400

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:

        cursor.execute("""
            SELECT id, category, description,
                   location, status
            FROM complaints
            ORDER BY id DESC
        """)

        existing_complaints = cursor.fetchall()

        new_category = normalize_text(category)
        new_location = normalize_text(location)
        new_description = normalize_text(description)

        # Check for duplicate complaints
        for old in existing_complaints:

            old_category = normalize_text(old["category"])
            old_location = normalize_text(old["location"])
            old_description = normalize_text(old["description"])

            if (
                new_category == old_category
                and new_location == old_location
            ):

                similarity = SequenceMatcher(
                    None,
                    new_description,
                    old_description
                ).ratio()

                if similarity >= 0.70:
                    return jsonify({
                        "duplicate": True,
                        "message": "A similar complaint already exists.",
                        "existing_complaint": {
                            "id": old["id"],
                            "category": old["category"],
                            "location": old["location"],
                            "status": old["status"]
                        }
                    }), 409

        # Photo upload
        photo_name = None
        file = request.files.get("photo")

        if file and file.filename:

            if not allowed_file(file.filename):
                return jsonify({
                    "error": "Invalid photo format"
                }), 400

            original_name = secure_filename(file.filename)
            extension = os.path.splitext(original_name)[1].lower()
            photo_name = uuid.uuid4().hex + extension

            file.save(
                os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    photo_name
                )
            )

        # Save complaint
        cursor.execute("""
            INSERT INTO complaints
            (name, category, description,
             location, photo, user_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            name,
            category,
            description,
            location,
            photo_name,
            session["user_id"]
        ))

        complaint_id = cursor.fetchone()["id"]
        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()

    return jsonify({
        "message": "Complaint submitted successfully",
        "complaint_id": complaint_id,
        "duplicate": False
    }), 201


# ==========================================
# ADMIN: VIEW ALL COMPLAINTS
# ==========================================

@app.route("/complaints", methods=["GET"])
@admin_required
def get_complaints():

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT *
            FROM complaints
            ORDER BY id DESC
        """)

        complaints = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([
        dict(row) for row in complaints
    ]), 200


# ==========================================
# PUBLIC COMPLAINT TRACKING
# ==========================================

@app.route("/complaints/<int:complaint_id>", methods=["GET"])
def track_complaint(complaint_id):

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT *
            FROM complaints
            WHERE id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if complaint is None:
        return jsonify({
            "error": "Complaint not found"
        }), 404

    return jsonify(dict(complaint)), 200


# ==========================================
# ADMIN: UPDATE COMPLAINT STATUS
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>",
    methods=["PATCH"]
)
@admin_required
def update_status(complaint_id):

    data = request.get_json(silent=True) or {}
    status = data.get("status")

    allowed_statuses = [
        "Pending",
        "In Progress",
        "Resolved"
    ]

    if status not in allowed_statuses:
        return jsonify({
            "error": "Invalid status"
        }), 400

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
        return jsonify({
            "error": "Complaint not found"
        }), 404

    return jsonify({
        "message": "Status updated successfully"
    }), 200


# ==========================================
# RUN SERVER
# ==========================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
