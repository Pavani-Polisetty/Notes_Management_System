
from email.message import EmailMessage
from datetime import datetime
import smtplib
import sqlite3

from flask import Flask, flash, redirect, render_template, request, session, url_for

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
import os
import re
import secrets
from pathlib import Path
from werkzeug.security import check_password_hash, generate_password_hash


# -------------------- FLASK CONFIGURATION --------------------

app = Flask(__name__)

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "notes-app-development-secret-key"
)

secret_key = os.environ.get("FLASK_SECRET_KEY")
if not secret_key:
    secret_key_file = Path(app.instance_path) / "flask_secret_key"
    try:
        secret_key = secret_key_file.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise RuntimeError(
            "Set FLASK_SECRET_KEY or provide instance/flask_secret_key."
        ) from error

if not secret_key:
    raise RuntimeError("The Flask secret key is empty.")

app.secret_key = secret_key


# -------------------- DATABASE CONNECTION --------------------

def get_connection():
    conn = sqlite3.connect("notes.db")
    conn.row_factory=sqlite3.Row
    return conn
    


def verify_password(cursor, user, password):
    stored_password = user[2]

    if stored_password.startswith(("scrypt:", "pbkdf2:")):
        return check_password_hash(stored_password, password)

    if secrets.compare_digest(stored_password, password):
        cursor.execute(
            "UPDATE users SET password = ? WHERE id = ?",
            (generate_password_hash(password), user[0]),
        )
        return True

    return False

# -------------------- MAIL CONFIGURATION --------------------

app.config["MAIL_SERVER"] = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
app.config["MAIL_PORT"] = int(os.environ.get("MAIL_PORT", "587"))
app.config["MAIL_USERNAME"] = os.environ.get("MAIL_USERNAME", "")
app.config["MAIL_PASSWORD"] = os.environ.get("MAIL_PASSWORD", "")
app.config["MAIL_DEFAULT_SENDER"] = os.environ.get(
    "MAIL_DEFAULT_SENDER", app.config["MAIL_USERNAME"]
)
app.config["SUPPORT_EMAIL"] = "pavanipolisetty514@gmail.com"

# Token Serializer
s = URLSafeTimedSerializer(app.secret_key)


def send_password_reset_email(recipient, reset_url):
    message = EmailMessage()
    message["Subject"] = "Password Reset Request"
    message["From"] = app.config["MAIL_DEFAULT_SENDER"]
    message["To"] = recipient
    message.set_content(
        "You requested a password reset. Use this link within one hour:\n\n"
        f"{reset_url}\n"
    )

    with smtplib.SMTP(
        app.config["MAIL_SERVER"], app.config["MAIL_PORT"], timeout=20
    ) as smtp:
        smtp.starttls()
        smtp.login(app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
        smtp.send_message(message)


def send_contact_message(form_data):
    message = EmailMessage()
    message["Subject"] = "New Notes Management support message"
    message["From"] = app.config["MAIL_DEFAULT_SENDER"]
    message["To"] = app.config["SUPPORT_EMAIL"]
    message["Reply-To"] = form_data["email"]
    message.set_content(
        f"Name: {form_data['first_name']} {form_data['last_name']}\n"
        f"Email: {form_data['email']}\n"
        f"Phone: {form_data['phone'] or 'Not provided'}\n"
        f"Subject: {form_data['subject']}\n"
        f"Reason: {form_data['reason']}\n\n"
        f"Message:\n{form_data['message']}\n"
    )

    with smtplib.SMTP(
        app.config["MAIL_SERVER"], app.config["MAIL_PORT"], timeout=20
    ) as smtp:
        smtp.starttls()
        smtp.login(app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
        smtp.send_message(message)


NOTE_CATEGORIES = ("Personal", "Work", "Study", "Ideas", "Reminders")


def format_note_points(content):
    points = []
    for line in content.splitlines():
        point = line.strip()
        if not point:
            continue
        point = re.sub(r"^(?:[•*-]\s*|\d+[.)]\s*)", "", point).strip()
        if point:
            points.append(f"• {point}")
    return "\n".join(points)


def note_for_template(row):
    if row is None:
        return None

    note = dict(row)
    for field in ("created_at", "updated_at"):
        value = note.get(field)
        if isinstance(value, str):
            note[field] = datetime.fromisoformat(value)
    return note


# -------------------- HOME PAGE --------------------

@app.route("/")
def Home():
    return render_template("home.html")


# -------------------- ABOUT PAGE --------------------

@app.route("/about")
def About():
    return render_template("about.html")


# -------------------- LOGIN --------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "GET":
        return render_template("login.html")

    username = request.form.get("username", "").strip()
    password = request.form["password"]

    try:
        db = get_connection()
    except RuntimeError as error:
        app.logger.error("Login is unavailable: ?", error)
        return render_template("login.html", message=str(error)), 503

    cursor = db.cursor()

    try:

        cursor.execute(
            "SELECT id, username, password, email FROM users "
            "WHERE username = ? COLLATE NOCASE",
            (username,),
        )

        user = cursor.fetchone()
        authenticated = user is not None and verify_password(
            cursor, user, password
        )
        if authenticated and user is not None:
            db.commit()

    finally:
        cursor.close()
        db.close()

    if authenticated:

        session.clear()

        session["email"] = user[3]
        session["user_id"] = user[0]
        session["username"] = user[1] or username
        session["logged_in"] = True
        flash("Login successful.", "success")
        return redirect("/dashboard")

    return render_template(
        "login.html",
        message="Invalid username or password."
    )


# -------------------- DASHBOARD --------------------

@app.route("/dashboard")
def dashboard():

    if not session.get("logged_in") or "email" not in session:
        return redirect("/login")

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT COUNT(*), "
            "COUNT(CASE WHEN created_at >= CURRENT_DATE THEN 1 END), "
            "COUNT(CASE WHEN is_favorite = 1 THEN 1 END) "
            "FROM notes WHERE user_id = ?",
            (session["user_id"],),
        )
        notes_count, notes_today, favorite_count = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    return render_template(
        "dashboard.html",
        username=session.get("username", session["email"]),
        notes_count=notes_count,
        notes_today=notes_today,
        favorite_count=favorite_count,
    )


# -------------------- LOGOUT --------------------

@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


# -------------------- REGISTRATION --------------------

@app.route("/register", methods=["GET", "POST"])
def Register():

    if request.method == "GET":
        return render_template("register.html")

    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form["password"]

    if not username or not email or not password:
        return render_template(
            "register.html",
            message="Enter a username, email address, and password.",
        )

    password_hash = generate_password_hash(password)

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT 1 FROM users "
            "WHERE username = ? COLLATE NOCASE OR email = ? COLLATE NOCASE "
            "LIMIT 1",
            (username, email),
        )
        if cursor.fetchone():
            return render_template(
                "register.html",
                message="User already exists. Please sign in or use different details.",
            )

        try:
            cursor.execute(
                "INSERT INTO users (username, email, password) "
                "VALUES (?, ?, ?)",
                (username, email, password_hash),
            )
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            cursor.execute(
                "SELECT 1 FROM users "
                "WHERE username = ? COLLATE NOCASE "
                "OR email = ? COLLATE NOCASE LIMIT 1",
                (username, email),
            )
            if cursor.fetchone():
                return render_template(
                    "register.html",
                    message="User already exists. Please sign in or use different details.",
                )
            raise

    finally:
        cursor.close()
        db.close()

    flash("Registration successful. Please log in.", "success")
    return redirect("/login")


# -------------------- FORGOT PASSWORD --------------------

@app.route("/forgot_password")
def forgot_password():

    return render_template("forgot_password.html")


# -------------------- SEND RESET LINK --------------------

@app.route("/send_reset_link", methods=["POST"])
def send_reset_link():
    email = request.form.get("email", "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        flash("Enter a valid email address.", "error")
        return redirect(url_for("forgot_password"))

    if not app.config["MAIL_USERNAME"] or not app.config["MAIL_PASSWORD"]:
        app.logger.error("Password-reset SMTP credentials are not configured.")
        flash(
            "Email sending is not configured. Set MAIL_USERNAME and MAIL_PASSWORD "
            "before starting the app.",
            "error",
        )
        return redirect(url_for("forgot_password"))

    # Connect to MySQL
    db = get_connection()
    cursor = db.cursor()

    try:

        # Check registered email
        cursor.execute(
            "SELECT email FROM users WHERE email = ?",
            (email,)
        )

        user = cursor.fetchone()

    finally:
        cursor.close()
        db.close()

    if user is None:
        flash(
            "If an account exists for that email, a reset link will be sent.",
            "info",
        )
        return redirect(url_for("forgot_password"))

    token = s.dumps(user[0], salt="password-reset-salt")
    link_path = url_for("reset_password", token=token)
    base_url = os.environ.get("APP_BASE_URL", request.url_root).rstrip("/")
    reset_link = f"{base_url}{link_path}"

    try:
        send_password_reset_email(user[0], reset_link)
    except (OSError, smtplib.SMTPException):
        app.logger.exception("Failed to send a password reset email.")
        flash(
            "The reset email could not be sent. Check the SMTP settings and try again.",
            "error",
        )
        return redirect(url_for("forgot_password"))

    flash(
        "If an account exists for that email, a reset link will be sent.",
        "success",
    )
    return redirect(url_for("forgot_password"))


# -------------------- RESET PASSWORD --------------------

@app.route("/reset_password/<token>", methods=["GET", "POST"])
def reset_password(token):

    try:

        email = s.loads(
            token,
            salt="password-reset-salt",
            max_age=3600
        )

    except (SignatureExpired, BadSignature):

        flash("Invalid or expired reset link!")

        return redirect(url_for("forgot_password"))

    if request.method == "POST":

        new_password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        # Check password confirmation
        if new_password != confirm_password:

            flash("Passwords do not match!")

            return redirect(request.url)

        if len(new_password) < 8:

            flash("Password must contain at least 8 characters!")

            return redirect(request.url)

        # Connect to MySQL
        db = get_connection()
        cursor = db.cursor()

        try:

            # Update password in database
            cursor.execute(
                "UPDATE users SET password = ? WHERE email = ?",
                (generate_password_hash(new_password), email)
            )

            db.commit()

        finally:
            cursor.close()
            db.close()

        flash("Password reset successful! Please login.", "success")

        return redirect(url_for("login"))

    return render_template("reset_password.html")


# -------------------- CONTACT PAGE --------------------

@app.route("/contact", methods=["GET", "POST"])
def contact():
    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":

        form_data = {
            field: request.form.get(field, "").strip()
            for field in (
                "first_name",
                "last_name",
                "email",
                "phone",
                "subject",
                "reason",
                "message"
            )
        }

        max_lengths = {
            "first_name": 80,
            "last_name": 80,
            "email": 254,
            "phone": 30,
            "subject": 160,
            "message": 10000
        }

        allowed_reasons = {
            "general-support",
            "notes",
            "account-access",
            "technical-issue",
            "other"
        }

        # Validate contact form
        if (
            not form_data["first_name"]
            or not form_data["last_name"]
            or not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+",
                form_data["email"]
            )
            or not form_data["subject"]
            or form_data["reason"] not in allowed_reasons
            or not form_data["message"]
        ):

            return render_template(
                "contact.html",
                form_data=form_data,
                error="Enter your name, a valid email, a subject, a contact reason, and a message."
            )

        if any(
            len(form_data[field]) > limit
            for field, limit in max_lengths.items()
        ):

            return render_template(
                "contact.html",
                form_data=form_data,
                error="One or more fields exceed the allowed length."
            )

        db = get_connection()
        cursor = db.cursor()

        try:

            cursor.execute(
                "INSERT INTO contact_messages "
                "(first_name, last_name, email, phone, subject, reason, message) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    form_data["first_name"],
                    form_data["last_name"],
                    form_data["email"],
                    form_data["phone"] or None,
                    form_data["subject"],
                    form_data["reason"],
                    form_data["message"]
                )
            )

            db.commit()

        except mysql.connector.Error:

            app.logger.exception("Failed to save contact message.")

            return render_template(
                "contact.html",
                form_data=form_data,
                error="We couldn't save your message right now. Please try again later."
            )

        finally:
            cursor.close()
            db.close()

        try:
            send_contact_message(form_data)
        except (OSError, smtplib.SMTPException, ValueError):
            app.logger.exception("Failed to email contact message to support.")
            flash(
                "Your message was saved, but we couldn't email it to support. "
                "Please try again later.",
                "error"
            )
            return redirect(url_for("contact"))

        flash(
            "Thanks for contacting us. Your message was sent to the support team.",
            "success"
        )

        return redirect(url_for("contact"))

    return render_template("contact.html")


# -------------------- ADMIN CONTACT MESSAGES --------------------

@app.route("/admin/contact-messages")
def contact_messages():

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    db = get_connection()
    cursor = db.cursor()

    try:

        cursor.execute(
            "SELECT id, first_name, last_name, email, phone, subject, reason, "
            "message, created_at FROM contact_messages "
            "ORDER BY created_at DESC"
        )

        messages = cursor.fetchall()

    finally:
        cursor.close()
        db.close()

    return render_template(
        "contact_messages.html",
        messages=messages
    )


# -------------------- ADD NOTE --------------------

@app.route("/addnote", methods=["GET", "POST"])
def add_note():

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "GET":
        return render_template("addnote.html", categories=NOTE_CATEGORIES)

    title = request.form.get("title", "").strip()
    content = format_note_points(request.form.get("content", "").strip())
    category = request.form.get("category", "Personal").strip()

    if (
        not title
        or not content
        or len(title) > 255
        or category not in NOTE_CATEGORIES
    ):
        flash("Enter a valid title, category, and note content.", "error")
        return redirect(url_for("add_note"))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "INSERT INTO notes "
            "(title, content, category, user_id, updated_at) "
            "VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
            (title, content, category, session["user_id"]),
        )
        db.commit()
    finally:
        cursor.close()
        db.close()

    flash("Note added successfully.", "success")
    return redirect(url_for("view_notes"))


# -------------------- VIEW ALL NOTES --------------------

@app.route("/viewall")
def view_notes():

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT id, title, content, category, is_favorite, "
            "created_at, updated_at "
            "FROM notes WHERE user_id = ? "
            "ORDER BY updated_at DESC, id DESC",
            (session["user_id"],),
        )
        notes = [note_for_template(row) for row in cursor.fetchall()]
    finally:
        cursor.close()
        db.close()

    return render_template("viewnotes.html", notes=notes)


# -------------------- VIEW ONE NOTE --------------------

@app.route("/viewnotes/<int:note_id>")
def view_note(note_id):

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT id, title, content, category, is_favorite, "
            "created_at, updated_at "
            "FROM notes WHERE id = ? AND user_id = ?",
            (note_id, session["user_id"]),
        )
        note = note_for_template(cursor.fetchone())
    finally:
        cursor.close()
        db.close()

    if note is None:
        flash("Note not found.", "error")
        return redirect(url_for("view_notes"))

    return render_template("singlenote.html", note=note)


# -------------------- UPDATE NOTE --------------------

@app.route("/updatenote/<int:note_id>", methods=["GET", "POST"])
def update_note(note_id):

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "SELECT id, title, content, category, created_at, updated_at "
            "FROM notes WHERE id = ? AND user_id = ?",
            (note_id, session["user_id"]),
        )
        note = note_for_template(cursor.fetchone())

        if note is None:
            flash("Note not found.", "error")
            return redirect(url_for("view_notes"))

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            content = format_note_points(request.form.get("content", "").strip())
            category = request.form.get("category", "Personal").strip()

            if (
                not title
                or not content
                or len(title) > 255
                or category not in NOTE_CATEGORIES
            ):
                flash(
                    "Enter a valid title, category, and note content.",
                    "error",
                )
                return redirect(url_for("update_note", note_id=note_id))

            cursor.execute(
                "UPDATE notes SET title = ?, content = ?, category = ?, "
                "updated_at = CURRENT_TIMESTAMP "
                "WHERE id = ? AND user_id = ?",
                (title, content, category, note_id, session["user_id"]),
            )
            db.commit()
            flash("Note updated successfully.", "success")
            return redirect(url_for("view_notes"))
    finally:
        cursor.close()
        db.close()

    return render_template(
        "updatenote.html", note=note, categories=NOTE_CATEGORIES
    )


# -------------------- TOGGLE NOTE FAVORITE --------------------

@app.route("/notes/<int:note_id>/favorite", methods=["POST"])
def toggle_note_favorite(note_id):

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "UPDATE notes SET is_favorite = "
            "CASE WHEN is_favorite = 1 THEN 0 ELSE 1 END "
            "WHERE id = ? AND user_id = ?",
            (note_id, session["user_id"]),
        )
        db.commit()
        updated = cursor.rowcount > 0
    finally:
        cursor.close()
        db.close()

    if updated:
        flash("Favorite status updated.", "success")
    else:
        flash("Note not found.", "error")

    return redirect(url_for("view_notes"))


# -------------------- DELETE NOTE --------------------

@app.route("/deletenote/<int:note_id>", methods=["POST"])
def delete_note(note_id):

    if not session.get("logged_in") or "user_id" not in session:
        return redirect(url_for("login"))

    db = get_connection()
    cursor = db.cursor()

    try:
        cursor.execute(
            "DELETE FROM notes WHERE id = ? AND user_id = ?",
            (note_id, session["user_id"]),
        )
        db.commit()
        deleted = cursor.rowcount > 0
    finally:
        cursor.close()
        db.close()

    if deleted:
        flash("Note deleted.", "success")
    else:
        flash("Note not found.", "error")

    return redirect(url_for("view_notes"))


# -------------------- RUN APPLICATION --------------------

if __name__ == "__main__":
    app.run(debug=True)
