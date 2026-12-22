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
import smtplib
import json
import urllib.request
from email.message import EmailMessage

# ==========================================
# CONFIGURATION
# ==========================================

load_dotenv(Path(__file__).with_name(".env"), override=True)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is missing")

IS_PRODUCTION = os.getenv("RENDER") == "true"

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://127.0.0.1:5500"
    ).split(",")
    if origin.strip()
]

CORS(
    app,
    supports_credentials=True,
    origins=allowed_origins
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="None" if IS_PRODUCTION else "Lax",
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
    MAX_CONTENT_LENGTH=5 * 1024 * 1024
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config["UPLOAD_FOLDER"] = os.path.join(BASE_DIR, "uploads")
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg"}


# ==========================================
# HELPERS
# ==========================================

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def normalize_text(value):
    value = (value or "").lower().strip()
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return " ".join(value.split())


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


def get_json():
    return request.get_json(silent=True) or {}


# ==========================================
# EMAIL NOTIFICATION
# ==========================================

def send_email_notification(to_email, subject, body):

    host = os.getenv("SMTP_HOST")
    username = os.getenv("SMTP_USERNAME")
    password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM")
    port = os.getenv("SMTP_PORT", "587")

    if not all([host, username, password, sender, to_email]):
        app.logger.warning(
            "Email skipped: one or more SMTP environment variables are missing."
        )
        return False

    try:
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = sender
        message["To"] = to_email
        message.set_content(body)

        with smtplib.SMTP(
            host,
            int(port),
            timeout=20
        ) as server:

            server.ehlo()
            server.starttls()
            server.ehlo()

            server.login(
                username.strip(),
                password.replace(" ", "").strip()
            )

            server.send_message(message)

        app.logger.info("Email notification sent successfully.")
        return True

    except Exception:
        app.logger.exception(
            "Email notification failed. Check SMTP configuration and recipient."
        )
        return False


# ==========================================
# SMS NOTIFICATION
# ==========================================

def send_sms_notification(phone, message):

    webhook = os.getenv("SMS_WEBHOOK_URL")
    api_key = os.getenv("SMS_API_KEY")

    if not webhook or not api_key or not phone:
        app.logger.info(
            "SMS skipped: SMS configuration is missing."
        )
        return False

    try:
        payload = json.dumps({
            "to": phone,
            "message": message
        }).encode("utf-8")

        req = urllib.request.Request(
            webhook,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + api_key
            },
            method="POST"
        )

        with urllib.request.urlopen(req, timeout=20) as response:
            success = 200 <= response.status < 300

            if success:
                app.logger.info("SMS provider accepted the request.")
            else:
                app.logger.warning(
                    "SMS provider returned status %s.",
                    response.status
                )

            return success

    except Exception:
        app.logger.exception("SMS notification failed.")
        return False


# ==========================================
# SEND NOTIFICATION TO USER
# ==========================================

def notify_user(user_id, subject, message):

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute(
            "SELECT email, phone FROM users WHERE id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not user:
        app.logger.warning(
            "Notification skipped: user not found."
        )
        return

    email_sent = send_email_notification(
        user["email"],
        subject,
        message
    )

    if email_sent:
        app.logger.info("User email notification completed.")
    else:
        app.logger.warning("User email notification was not sent.")

    sms_sent = send_sms_notification(
        user["phone"],
        message
    )

    if sms_sent:
        app.logger.info("User SMS notification completed.")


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
            ALTER TABLE complaints
            ADD COLUMN IF NOT EXISTS latitude DOUBLE PRECISION
        """)

        cursor.execute("""
            ALTER TABLE complaints
            ADD COLUMN IF NOT EXISTS longitude DOUBLE PRECISION
        """)

        cursor.execute("""
            ALTER TABLE complaints
            ADD COLUMN IF NOT EXISTS assigned_worker VARCHAR(255)
        """)

        cursor.execute("""
            ALTER TABLE complaints
            ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP
            DEFAULT CURRENT_TIMESTAMP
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

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS complaint_history (
                id BIGSERIAL PRIMARY KEY,
                complaint_id BIGINT NOT NULL
                    REFERENCES complaints(id) ON DELETE CASCADE,
                status VARCHAR(30) NOT NULL,
                note TEXT,
                changed_by VARCHAR(255),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS complaint_feedback (
                id BIGSERIAL PRIMARY KEY,
                complaint_id BIGINT NOT NULL
                    REFERENCES complaints(id) ON DELETE CASCADE,
                user_id BIGINT NOT NULL
                    REFERENCES users(id) ON DELETE CASCADE,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (complaint_id, user_id)
            )
        """)

        cursor.execute("""
            INSERT INTO complaint_history
                (complaint_id, status, note, changed_by)
            SELECT c.id, c.status, 'Existing complaint', 'System'
            FROM complaints c
            WHERE NOT EXISTS (
                SELECT 1 FROM complaint_history h
                WHERE h.complaint_id = c.id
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

    data = get_json()

    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    phone = str(data.get("phone", "")).strip()
    password = data.get("password", "")

    if not all([name, email, phone, password]):
        return jsonify({"error": "All fields are required"}), 400

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"error": "Invalid email address"}), 400

    if not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone):
        return jsonify({
            "error": "Enter a valid Indian mobile number"
        }), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must contain at least 8 characters"
        }), 400

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            INSERT INTO users (name, email, phone, password_hash)
            VALUES (%s, %s, %s, %s)
            RETURNING id
        """, (
            name,
            email,
            phone,
            generate_password_hash(password)
        ))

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
# CITIZEN LOGIN / LOGOUT
# ==========================================

@app.route("/auth/login", methods=["POST"])
def citizen_login():

    data = get_json()

    email = str(data.get("email", "")).strip().lower()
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
            FROM users WHERE email = %s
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
    })


@app.route("/auth/logout", methods=["POST"])
@citizen_required
def citizen_logout():

    session.clear()

    return jsonify({
        "message": "Logged out successfully"
    })


# ==========================================
# CITIZEN PROFILE
# ==========================================

@app.route("/auth/profile", methods=["GET", "PATCH"])
@citizen_required
def profile():

    user_id = session["user_id"]

    if request.method == "GET":

        db = get_connection()
        cursor = db.cursor(cursor_factory=RealDictCursor)

        try:
            cursor.execute("""
                SELECT id, name, email, phone, created_at
                FROM users WHERE id = %s
            """, (user_id,))

            user = cursor.fetchone()

        finally:
            cursor.close()
            db.close()

        if not user:
            return jsonify({"error": "User not found"}), 404

        return jsonify(dict(user))

    data = get_json()

    name = str(data.get("name", "")).strip()
    phone = str(data.get("phone", "")).strip()

    if not name or not re.fullmatch(r"(?:\+91)?[6-9]\d{9}", phone):
        return jsonify({
            "error": "Enter a valid name and Indian phone number"
        }), 400

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            UPDATE users
            SET name = %s, phone = %s
            WHERE id = %s
        """, (name, phone, user_id))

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
    })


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
            SELECT id, name, category, description, location,
                   latitude, longitude, status, photo,
                   assigned_worker, updated_at
            FROM complaints
            WHERE user_id = %s
            ORDER BY id DESC
        """, (session["user_id"],))

        rows = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in rows])


# ==========================================
# FOLLOW / UNFOLLOW COMPLAINT
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>/follow",
    methods=["POST", "DELETE"]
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

        if request.method == "POST":

            cursor.execute("""
                INSERT INTO complaint_followers
                    (complaint_id, user_id)
                VALUES (%s, %s)
                ON CONFLICT (complaint_id, user_id) DO NOTHING
            """, (complaint_id, session["user_id"]))

            db.commit()

            return jsonify({
                "message": "Complaint followed successfully",
                "complaint": dict(complaint)
            })

        cursor.execute("""
            DELETE FROM complaint_followers
            WHERE complaint_id = %s AND user_id = %s
        """, (complaint_id, session["user_id"]))

        deleted = cursor.rowcount
        db.commit()

        if not deleted:
            return jsonify({
                "message": "You are not following this complaint"
            }), 404

        return jsonify({
            "message": "Complaint unfollowed successfully"
        })

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()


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
            SELECT c.id, c.name, c.category, c.description,
                   c.location, c.latitude, c.longitude, c.status,
                   c.photo, c.assigned_worker, c.updated_at,
                   cf.followed_at
            FROM complaint_followers cf
            JOIN complaints c ON c.id = cf.complaint_id
            WHERE cf.user_id = %s
            ORDER BY cf.followed_at DESC
        """, (session["user_id"],))

        rows = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in rows])
# ==========================================
# ADMIN LOGIN / CHECK / LOGOUT
# ==========================================

@app.route("/admin/login", methods=["POST"])
def admin_login():

    data = get_json()

    username = data.get("username", "")
    password = data.get("password", "")

    admin_username = os.getenv("ADMIN_USERNAME")
    password_hash = os.getenv("ADMIN_PASSWORD_HASH")

    if not admin_username or not password_hash:
        return jsonify({
            "error": "Admin credentials not configured"
        }), 500

    if username != admin_username or not check_password_hash(
        password_hash, password
    ):
        return jsonify({
            "error": "Invalid username or password"
        }), 401

    session.clear()
    session["admin_logged_in"] = True

    return jsonify({
        "message": "Admin login successful"
    })


@app.route("/admin/check", methods=["GET"])
def check_admin():

    if session.get("admin_logged_in"):
        return jsonify({"logged_in": True})

    return jsonify({"logged_in": False}), 401


@app.route("/admin/logout", methods=["POST"])
def admin_logout():

    session.clear()

    return jsonify({
        "message": "Admin logged out successfully"
    })


# ==========================================
# SUBMIT COMPLAINT WITH GPS AND DUPLICATE CHECK
# ==========================================

@app.route("/complaints", methods=["POST"])
@citizen_required
def submit_complaint():

    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()

    if not all([name, category, description, location]):
        return jsonify({
            "error": "All fields are required"
        }), 400

    try:
        latitude_value = request.form.get("latitude")
        longitude_value = request.form.get("longitude")

        latitude = float(latitude_value) if latitude_value else None
        longitude = float(longitude_value) if longitude_value else None

        if latitude is not None and not -90 <= latitude <= 90:
            raise ValueError()

        if longitude is not None and not -180 <= longitude <= 180:
            raise ValueError()

    except (ValueError, TypeError):
        return jsonify({
            "error": "Invalid GPS coordinates"
        }), 400

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)
    photo_name = None

    try:
        cursor.execute("""
            SELECT id, category, description, location, status
            FROM complaints
            ORDER BY id DESC
            LIMIT 1000
        """)

        existing = cursor.fetchall()

        new_category = normalize_text(category)
        new_location = normalize_text(location)
        new_description = normalize_text(description)

        for old in existing:

            if (
                normalize_text(old["category"]) == new_category
                and normalize_text(old["location"]) == new_location
            ):

                similarity = SequenceMatcher(
                    None,
                    new_description,
                    normalize_text(old["description"])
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

        uploaded_file = request.files.get("photo")

        if uploaded_file and uploaded_file.filename:

            if not allowed_file(uploaded_file.filename):
                return jsonify({
                    "error": "Only JPG, JPEG and PNG photos are allowed"
                }), 400

            extension = os.path.splitext(
                secure_filename(uploaded_file.filename)
            )[1].lower()

            photo_name = uuid.uuid4().hex + extension

            uploaded_file.save(
                os.path.join(
                    app.config["UPLOAD_FOLDER"],
                    photo_name
                )
            )

        cursor.execute("""
            INSERT INTO complaints
            (name, category, description, location, photo,
             user_id, latitude, longitude)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            name,
            category,
            description,
            location,
            photo_name,
            session["user_id"],
            latitude,
            longitude
        ))

        complaint_id = cursor.fetchone()["id"]

        cursor.execute("""
            INSERT INTO complaint_history
            (complaint_id, status, note, changed_by)
            VALUES (%s, 'Pending', 'Complaint submitted', 'System')
        """, (complaint_id,))

        db.commit()

    except Exception:
        db.rollback()

        if photo_name:
            try:
                os.remove(
                    os.path.join(
                        app.config["UPLOAD_FOLDER"],
                        photo_name
                    )
                )
            except OSError:
                pass

        raise

    finally:
        cursor.close()
        db.close()

    # Send notification after successful database commit.
    try:
        notify_user(
            session["user_id"],
            "Complaint submitted",
            f"Your complaint #{complaint_id} has been submitted successfully."
        )
    except Exception:
        app.logger.exception(
            "Complaint notification process failed."
        )

    return jsonify({
        "message": "Complaint submitted successfully",
        "complaint_id": complaint_id,
        "duplicate": False
    }), 201


# ==========================================
# ADMIN VIEW ALL COMPLAINTS
# ==========================================

@app.route("/complaints", methods=["GET"])
@admin_required
def get_complaints():

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT c.*, u.email AS citizen_email,
                   u.phone AS citizen_phone
            FROM complaints c
            LEFT JOIN users u ON u.id = c.user_id
            ORDER BY c.id DESC
        """)

        rows = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in rows])


# ==========================================
# PUBLIC COMPLAINT TRACKING
# ==========================================

@app.route("/complaints/<int:complaint_id>", methods=["GET"])
def track_complaint(complaint_id):

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT id, name, category, description, location,
                   latitude, longitude, status, photo,
                   assigned_worker, updated_at
            FROM complaints
            WHERE id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if not complaint:
        return jsonify({
            "error": "Complaint not found"
        }), 404

    return jsonify(dict(complaint))


# ==========================================
# COMPLAINT STATUS HISTORY
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>/history",
    methods=["GET"]
)
def complaint_history(complaint_id):

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT status, note, changed_by, created_at
            FROM complaint_history
            WHERE complaint_id = %s
            ORDER BY created_at ASC
        """, (complaint_id,))

        rows = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in rows])


# ==========================================
# ADMIN UPDATE STATUS + NOTIFY OWNER/FOLLOWERS
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>",
    methods=["PATCH"]
)
@admin_required
def update_status(complaint_id):

    data = get_json()

    status = data.get("status")
    note = str(data.get("note", "")).strip()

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
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            UPDATE complaints
            SET status = %s, updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
            RETURNING id
        """, (status, complaint_id))

        if not cursor.fetchone():
            db.rollback()
            return jsonify({
                "error": "Complaint not found"
            }), 404

        cursor.execute("""
            INSERT INTO complaint_history
            (complaint_id, status, note, changed_by)
            VALUES (%s, %s, %s, 'Admin')
        """, (complaint_id, status, note or "Status updated"))

        cursor.execute("""
            SELECT DISTINCT user_id
            FROM complaint_followers
            WHERE complaint_id = %s
        """, (complaint_id,))

        followers = cursor.fetchall()

        cursor.execute("""
            SELECT user_id
            FROM complaints
            WHERE id = %s
        """, (complaint_id,))

        owner = cursor.fetchone()

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()

    message = (
        f"Complaint #{complaint_id} status changed to {status}."
    )

    recipient_ids = {
        row["user_id"] for row in followers
    }

    if owner and owner["user_id"]:
        recipient_ids.add(owner["user_id"])

    for user_id in recipient_ids:
        try:
            notify_user(
                user_id,
                "Complaint status updated",
                message
            )
        except Exception:
            app.logger.exception(
                "Notification failed for a complaint recipient."
            )

    return jsonify({
        "message": "Status updated successfully"
    })


# ==========================================
# ADMIN ASSIGN WORKER
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>/assign",
    methods=["PATCH"]
)
@admin_required
def assign_worker(complaint_id):

    data = get_json()
    worker = str(data.get("worker", "")).strip()

    if not worker:
        return jsonify({
            "error": "Worker name is required"
        }), 400

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            UPDATE complaints
            SET assigned_worker = %s,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (worker, complaint_id))

        if cursor.rowcount == 0:
            db.rollback()
            return jsonify({
                "error": "Complaint not found"
            }), 404

        cursor.execute("""
            INSERT INTO complaint_history
            (complaint_id, status, note, changed_by)
            VALUES (%s, 'Pending', %s, 'Admin')
        """, (
            complaint_id,
            "Assigned to worker: " + worker
        ))

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()

    return jsonify({
        "message": "Worker assigned successfully"
    })


# ==========================================
# CITIZEN FEEDBACK
# ==========================================

@app.route(
    "/complaints/<int:complaint_id>/feedback",
    methods=["POST"]
)
@citizen_required
def submit_feedback(complaint_id):

    data = get_json()

    try:
        rating = int(data.get("rating"))
    except (ValueError, TypeError):
        return jsonify({
            "error": "Rating must be between 1 and 5"
        }), 400

    comment = str(data.get("comment", "")).strip()

    if not 1 <= rating <= 5:
        return jsonify({
            "error": "Rating must be between 1 and 5"
        }), 400

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute("""
            SELECT id, status, user_id
            FROM complaints
            WHERE id = %s
        """, (complaint_id,))

        complaint = cursor.fetchone()

        if not complaint:
            return jsonify({
                "error": "Complaint not found"
            }), 404

        if complaint[1] != "Resolved":
            return jsonify({
                "error": "Feedback is available after resolution"
            }), 400

        if complaint[2] != session["user_id"]:
            return jsonify({
                "error": "Only the complaint owner can submit feedback"
            }), 403

        cursor.execute("""
            INSERT INTO complaint_feedback
            (complaint_id, user_id, rating, comment)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (complaint_id, user_id)
            DO UPDATE SET
                rating = EXCLUDED.rating,
                comment = EXCLUDED.comment,
                created_at = CURRENT_TIMESTAMP
        """, (
            complaint_id,
            session["user_id"],
            rating,
            comment
        ))

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        cursor.close()
        db.close()

    return jsonify({
        "message": "Feedback submitted successfully"
    })


# ==========================================
# ADMIN ANALYTICS
# ==========================================

@app.route("/admin/analytics", methods=["GET"])
@admin_required
def admin_analytics():

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT
                COUNT(*) AS total,
                COUNT(*) FILTER (
                    WHERE status = 'Pending'
                ) AS pending,
                COUNT(*) FILTER (
                    WHERE status = 'In Progress'
                ) AS in_progress,
                COUNT(*) FILTER (
                    WHERE status = 'Resolved'
                ) AS resolved
            FROM complaints
        """)

        summary = cursor.fetchone()

        cursor.execute("""
            SELECT category, COUNT(*) AS count
            FROM complaints
            GROUP BY category
            ORDER BY count DESC
        """)

        categories = cursor.fetchall()

        cursor.execute("""
            SELECT AVG(rating)::NUMERIC(3,2) AS average_rating
            FROM complaint_feedback
        """)

        feedback = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    return jsonify({
        "summary": dict(summary),
        "categories": [
            dict(row) for row in categories
        ],
        "average_rating": (
            float(feedback["average_rating"])
            if feedback["average_rating"] is not None
            else None
        )
    })


# ==========================================
# ADMIN DELAYED COMPLAINT REPORT
# ==========================================

@app.route(
    "/admin/delayed-complaints",
    methods=["GET"]
)
@admin_required
def delayed_complaints():

    days = request.args.get(
        "days",
        default=7,
        type=int
    )

    days = max(1, min(days, 365))

    db = get_connection()
    cursor = db.cursor(cursor_factory=RealDictCursor)

    try:
        cursor.execute("""
            SELECT id, category, location, status, updated_at
            FROM complaints
            WHERE status != 'Resolved'
              AND updated_at <
                  CURRENT_TIMESTAMP - (%s * INTERVAL '1 day')
            ORDER BY updated_at ASC
        """, (days,))

        rows = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return jsonify([dict(row) for row in rows])


# ==========================================
# ERROR HANDLERS
# ==========================================

@app.errorhandler(413)
def file_too_large(error):

    return jsonify({
        "error": "Photo size must be 5 MB or less"
    }), 413


@app.errorhandler(500)
def internal_error(error):

    app.logger.exception("Internal server error")

    return jsonify({
        "error": "Internal server error"
    }), 500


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
