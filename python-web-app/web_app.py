from datetime import date
import secrets
import sqlite3
import hmac
from typing import Optional

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import StudentDatabase


def create_app(database: Optional[StudentDatabase] = None) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = secrets.token_hex(32)
    student_database = database or StudentDatabase()
    teacher_only_endpoints = {
        "add_student",
        "edit_student",
        "delete_student",
        "student_detail",
        "record_attendance",
        "add_marks",
        "teacher_accounts",
        "create_student_registration_code",
    }

    def landing_endpoint(role: str) -> str:
        return "student_dashboard" if role == "student" else "dashboard"

    @app.before_request
    def protect_routes():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)

        if request.method == "POST":
            submitted_token = request.form.get("_csrf_token", "")
            if not hmac.compare_digest(
                session["_csrf_token"], submitted_token
            ):
                abort(400, description="Invalid or missing CSRF token.")

        if request.endpoint == "static":
            return None

        has_users = student_database.has_users()
        if not has_users:
            if request.endpoint == "setup":
                return None
            return redirect(url_for("setup"))

        if request.endpoint in {"login", "setup", "student_register"}:
            if session.get("user_id"):
                return redirect(
                    url_for(landing_endpoint(session.get("role", "teacher")))
                )
            return None

        if not session.get("user_id"):
            return redirect(url_for("login"))
        role = session.get("role")
        if role == "student" and request.endpoint in teacher_only_endpoints:
            abort(403)
        if role == "student" and request.endpoint == "dashboard":
            return redirect(url_for("student_dashboard"))
        if role == "teacher" and request.endpoint == "student_dashboard":
            return redirect(url_for("dashboard"))
        if role not in {"teacher", "student"}:
            session.clear()
            return redirect(url_for("login"))
        return None

    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token_value": session.get("_csrf_token", "")}

    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        if student_database.has_users():
            return redirect(url_for("login"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if len(username) < 3:
                flash("Username must be at least 3 characters.", "error")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
            elif password != confirm_password:
                flash("The passwords do not match.", "error")
            else:
                try:
                    user_id = student_database.create_user(
                        username, generate_password_hash(password), role="teacher"
                    )
                except sqlite3.IntegrityError:
                    flash("That username is already in use.", "error")
                else:
                    session.clear()
                    session["user_id"] = user_id
                    session["username"] = username
                    session["role"] = "teacher"
                    session["_csrf_token"] = secrets.token_urlsafe(32)
                    flash("Teacher account created. You are now signed in.", "success")
                    return redirect(url_for("dashboard"))

        return render_template("setup.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            account_type = request.form.get("account_type", "")
            user = student_database.get_user_by_username(username)
            if (
                user
                and user["role"] == account_type
                and check_password_hash(user["password_hash"], password)
            ):
                session.clear()
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                session["role"] = user["role"]
                if user["role"] == "student":
                    session["student_id"] = user["student_id"]
                session["_csrf_token"] = secrets.token_urlsafe(32)
                return redirect(url_for(landing_endpoint(user["role"])))
            flash("Invalid username, password, or account type.", "error")
        return render_template("login.html")

    @app.route("/student/register", methods=["GET", "POST"])
    def student_register():
        if not student_database.has_users():
            return redirect(url_for("setup"))

        if request.method == "POST":
            roll_no = request.form.get("roll_no", "").strip()
            enrollment_code = request.form.get("enrollment_code", "").strip()
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if not roll_no:
                flash("Enter the roll number assigned by your teacher.", "error")
            elif not enrollment_code:
                flash("Enter the one-time registration code provided by your teacher.", "error")
            elif len(username) < 3:
                flash("Username must be at least 3 characters.", "error")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
            elif password != confirm_password:
                flash("The passwords do not match.", "error")
            else:
                student = student_database.get_student_by_roll_no(roll_no)
                if student is None:
                    flash(
                        "No student has that roll number. Ask a teacher to add you first.",
                        "error",
                    )
                elif student_database.student_has_account(student["id"]):
                    flash("An account is already registered for that student.", "error")
                else:
                    enrollment_hash = student["enrollment_code_hash"]
                    if (
                        enrollment_hash is None
                        or not check_password_hash(enrollment_hash, enrollment_code)
                    ):
                        flash("Invalid or expired student registration code.", "error")
                    else:
                        user_id, status = student_database.register_student_user(
                            roll_no,
                            username,
                            generate_password_hash(password),
                            enrollment_hash,
                        )
                        if status == "student_already_registered":
                            flash("An account is already registered for that student.", "error")
                        elif status == "username_taken":
                            flash("That username is already in use.", "error")
                        elif status == "invalid_enrollment_code":
                            flash("Invalid or expired student registration code.", "error")
                        elif status == "student_not_found":
                            flash("Student record not found. Ask a teacher for help.", "error")
                        else:
                            session.clear()
                            session["user_id"] = user_id
                            session["username"] = username
                            session["role"] = "student"
                            session["student_id"] = student["id"]
                            session["_csrf_token"] = secrets.token_urlsafe(32)
                            flash("Student account created.", "success")
                            return redirect(url_for("student_dashboard"))
        return render_template("student_register.html")

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("login"))

    @app.route("/teachers", methods=["GET", "POST"])
    def teacher_accounts():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if len(username) < 3:
                flash("Username must be at least 3 characters.", "error")
            elif len(password) < 8:
                flash("Password must be at least 8 characters.", "error")
            else:
                try:
                    student_database.create_user(
                        username, generate_password_hash(password), role="teacher"
                    )
                except sqlite3.IntegrityError:
                    flash("That username is already in use.", "error")
                else:
                    flash("Teacher account created.", "success")
                    return redirect(url_for("teacher_accounts"))
        return render_template(
            "teacher_accounts.html",
            teachers=student_database.get_teacher_users(),
            students=student_database.get_students_for_enrollment(),
        )

    @app.post("/students/<int:student_id>/registration-code")
    def create_student_registration_code(student_id: int):
        student = student_database.get_student(student_id)
        if student is None:
            flash("Student not found.", "error")
        else:
            code = secrets.token_urlsafe(9)
            if student_database.set_student_enrollment_code(
                student_id, generate_password_hash(code)
            ):
                flash(
                    f"One-time signup code for roll {student['roll_no']}: {code}. "
                    "Share it privately with this student.",
                    "success",
                )
            else:
                flash("This student account is already registered.", "error")
        return redirect(url_for("teacher_accounts"))

    @app.get("/")
    def dashboard():
        query = request.args.get("q", "").strip()
        students = (
            student_database.search_students(query)
            if query
            else student_database.get_all_students()
        )
        return render_template(
            "dashboard.html",
            students=students,
            query=query,
            total_students=len(student_database.get_all_students()),
            today=date.today().isoformat(),
        )

    @app.get("/student")
    def student_dashboard():
        student_id = session.get("student_id")
        student = (
            student_database.get_student_account_profile(student_id)
            if student_id
            else None
        )
        if student is None:
            abort(403)
        total, present = student_database.get_attendance_summary(student_id)
        percentage = present / total * 100 if total else 0
        return render_template(
            "student_portal.html",
            student=student,
            attendance=student_database.get_attendance(student_id),
            marks=student_database.get_marks(student_id),
            total_attendance=total,
            present_attendance=present,
            attendance_percentage=percentage,
        )

    @app.route("/students/add", methods=["GET", "POST"])
    def add_student():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            roll_no = request.form.get("roll_no", "").strip()
            class_name = request.form.get("class_name", "").strip()
            branch = request.form.get("branch", "").strip()
            semester = request.form.get("semester", "").strip()
            if not name or not roll_no or not branch or not semester:
                flash("Name, roll number, branch, and semester are required.", "error")
            else:
                try:
                    enrollment_code = secrets.token_urlsafe(9)
                    student_database.add_student(
                        name,
                        roll_no,
                        class_name,
                        request.form.get("email", ""),
                        request.form.get("phone", ""),
                        enrollment_code_hash=generate_password_hash(enrollment_code),
                        branch=branch,
                        semester=semester,
                    )
                except sqlite3.IntegrityError:
                    flash("That roll number is already in use.", "error")
                else:
                    flash(
                        f"Student added. One-time signup code for roll {roll_no}: "
                        f"{enrollment_code}. Share it privately with the student.",
                        "success",
                    )
                    return redirect(url_for("dashboard"))
        return render_template("student_form.html", student=None)

    @app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
    def edit_student(student_id: int):
        student = student_database.get_student(student_id)
        if student is None:
            flash("Student not found.", "error")
            return redirect(url_for("dashboard"))

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            roll_no = request.form.get("roll_no", "").strip()
            class_name = request.form.get("class_name", "").strip()
            branch = request.form.get("branch", "").strip()
            semester = request.form.get("semester", "").strip()
            if not name or not roll_no or not branch or not semester:
                flash("Name, roll number, branch, and semester are required.", "error")
            else:
                try:
                    student_database.update_student(
                        student_id,
                        name,
                        roll_no,
                        class_name,
                        request.form.get("email", ""),
                        request.form.get("phone", ""),
                        branch,
                        semester,
                    )
                except sqlite3.IntegrityError:
                    flash("That roll number is already in use.", "error")
                else:
                    flash("Student updated successfully.", "success")
                    return redirect(url_for("dashboard"))
        return render_template("student_form.html", student=student)

    @app.post("/students/<int:student_id>/delete")
    def delete_student(student_id: int):
        if student_database.delete_student(student_id):
            flash("Student and related records deleted.", "success")
        else:
            flash("Student not found.", "error")
        return redirect(url_for("dashboard"))

    @app.get("/students/<int:student_id>")
    def student_detail(student_id: int):
        student = student_database.get_student(student_id)
        if student is None:
            flash("Student not found.", "error")
            return redirect(url_for("dashboard"))
        total, present = student_database.get_attendance_summary(student_id)
        percentage = present / total * 100 if total else 0
        return render_template(
            "student_detail.html",
            student=student,
            attendance=student_database.get_attendance(student_id),
            marks=student_database.get_marks(student_id),
            total_attendance=total,
            present_attendance=present,
            attendance_percentage=percentage,
            today=date.today().isoformat(),
        )

    @app.post("/students/<int:student_id>/attendance")
    def record_attendance(student_id: int):
        return_to_dashboard = request.form.get("return_to") == "dashboard"
        detail_url = url_for("student_detail", student_id=student_id)

        if student_database.get_student(student_id) is None:
            flash("Student not found.", "error")
            return redirect(url_for("dashboard") if return_to_dashboard else detail_url)

        attendance_date = request.form.get("date", "").strip()
        status = request.form.get("status", "")
        try:
            date.fromisoformat(attendance_date)
        except ValueError:
            flash("Enter a valid attendance date.", "error")
        else:
            if status not in {"present", "absent"}:
                flash("Choose present or absent.", "error")
            else:
                student_database.mark_attendance(
                    student_id, attendance_date, status == "present"
                )
                flash("Attendance saved.", "success")
        return redirect(url_for("dashboard") if return_to_dashboard else detail_url)

    @app.post("/students/<int:student_id>/marks")
    def add_marks(student_id: int):
        return_to_dashboard = request.form.get("return_to") == "dashboard"
        detail_url = url_for("student_detail", student_id=student_id)

        if student_database.get_student(student_id) is None:
            flash("Student not found.", "error")
            return redirect(url_for("dashboard") if return_to_dashboard else detail_url)

        subject = request.form.get("subject", "").strip()
        exam_date = request.form.get("exam_date", "").strip()
        try:
            score = float(request.form.get("score", ""))
            max_score = float(request.form.get("max_score", ""))
            date.fromisoformat(exam_date)
            if not subject or score < 0 or max_score <= 0 or score > max_score:
                raise ValueError
        except ValueError:
            flash("Enter a subject, valid date, and marks within the maximum.", "error")
        else:
            student_database.add_mark(
                student_id, subject, score, max_score, exam_date
            )
            flash("Marks added successfully.", "success")
        return redirect(url_for("dashboard") if return_to_dashboard else detail_url)

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
