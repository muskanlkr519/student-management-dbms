import re
import tempfile
import unittest
from pathlib import Path

from database import StudentDatabase
from web_app import create_app
from werkzeug.security import generate_password_hash


class StudentWebAppTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.database = StudentDatabase(
            Path(temporary_directory.name) / "web-test.db"
        )
        self.student_id = self.database.add_student(
            "Demo Student", "WEB-1", "10-A", "demo@example.com", "1234567890"
        )
        self.enrollment_code = "join-demo-code"
        self.database.set_student_enrollment_code(
            self.student_id, generate_password_hash(self.enrollment_code)
        )
        app = create_app(self.database)
        app.config["TESTING"] = True
        self.client = app.test_client()
        setup_page = self.client.get("/setup")
        self.assertEqual(setup_page.status_code, 200)
        csrf_token = self._extract_csrf_token(setup_page.data)
        setup_response = self.client.post(
            "/setup",
            data={
                "_csrf_token": csrf_token,
                "account_type": "teacher",
                "username": "admin",
                "password": "secure-pass-123",
                "confirm_password": "secure-pass-123",
            },
        )
        self.assertEqual(setup_response.status_code, 302)
        self.csrf_token = self._extract_csrf_token(self.client.get("/").data)

    @staticmethod
    def _extract_csrf_token(page: bytes) -> str:
        match = re.search(rb'name="_csrf_token" value="([^"]+)"', page)
        if match is None:
            raise AssertionError("The page did not include a CSRF token.")
        return match.group(1).decode()

    def _post(self, path: str, data: dict[str, str], **kwargs):
        return self.client.post(
            path, data={"_csrf_token": self.csrf_token, **data}, **kwargs
        )

    def _logout_student(self) -> None:
        student_page = self.client.get("/student", follow_redirects=True)
        token = self._extract_csrf_token(student_page.data)
        self.client.post(
            "/logout",
            data={"_csrf_token": token},
            follow_redirects=True,
        )

    def test_dashboard_search_and_student_profile(self) -> None:
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn(b"Demo Student", self.client.get("/?q=WEB-1").data)
        self.assertEqual(
            self.client.get(f"/students/{self.student_id}").status_code, 200
        )

    def test_add_edit_attendance_and_marks(self) -> None:
        response = self._post(
            "/students/add",
            data={
                "name": "New Student",
                "roll_no": "WEB-2",
                "branch": "Computer Science",
                "semester": "3rd",
                "class_name": "10-B",
            },
        )
        self.assertEqual(response.status_code, 302)
        student = self.database.get_student_by_roll_no("WEB-2")
        self.assertEqual(student["branch"], "Computer Science")
        self.assertEqual(student["semester"], "3rd")
        self.assertIn(b"New Student", self.client.get("/").data)
        self.assertIn(b"Computer Science", self.client.get("/").data)

        response = self._post(
            f"/students/{self.student_id}/edit",
            data={
                "name": "Updated Student",
                "roll_no": "WEB-1",
                "branch": "Information Technology",
                "semester": "4th",
                "class_name": "10-A",
                "email": "",
                "phone": "",
            },
        )
        self.assertEqual(response.status_code, 302)
        student = self.database.get_student(self.student_id)
        self.assertEqual(student["branch"], "Information Technology")
        self.assertEqual(student["semester"], "4th")

        self.assertEqual(
            self._post(
                f"/students/{self.student_id}/attendance",
                data={"date": "2026-12-14", "status": "present"},
            ).status_code,
            302,
        )
        self.assertEqual(
            self._post(
                f"/students/{self.student_id}/marks",
                data={
                    "subject": "Math",
                    "score": "90",
                    "max_score": "100",
                    "exam_date": "2026-12-14",
                },
            ).status_code,
            302,
        )
        detail = self.client.get(f"/students/{self.student_id}").data
        self.assertIn(b"Updated Student", detail)
        self.assertIn(b"Math", detail)
        self.assertIn(b"90.0/100.0", detail)

    def test_duplicate_roll_number_is_reported(self) -> None:
        response = self._post(
            "/students/add",
            data={
                "name": "Another Student",
                "roll_no": "WEB-1",
                "branch": "Computer Science",
                "semester": "1st",
                "class_name": "10-C",
            },
            follow_redirects=True,
        )
        self.assertIn(b"already in use", response.data)

    def test_dashboard_can_record_attendance_and_marks_inline(self) -> None:
        dashboard = self.client.get("/")
        self.assertIn(b"Save attendance", dashboard.data)
        self.assertIn(b"Save marks", dashboard.data)

        attendance_response = self._post(
            f"/students/{self.student_id}/attendance",
            data={
                "date": "2026-12-14",
                "status": "present",
                "return_to": "dashboard",
            },
        )
        self.assertEqual(attendance_response.status_code, 302)
        self.assertEqual(attendance_response.headers["Location"], "/")
        self.assertEqual(
            self.database.get_attendance_summary(self.student_id), (1, 1)
        )

        marks_response = self._post(
            f"/students/{self.student_id}/marks",
            data={
                "subject": "Mathematics",
                "score": "90",
                "max_score": "100",
                "exam_date": "2026-12-14",
                "return_to": "dashboard",
            },
        )
        self.assertEqual(marks_response.status_code, 302)
        self.assertEqual(marks_response.headers["Location"], "/")
        self.assertEqual(self.database.get_marks(self.student_id)[0]["subject"], "Mathematics")

    def test_login_logout_and_protected_dashboard(self) -> None:
        self._post("/logout", {}, follow_redirects=True)
        login_page = self.client.get("/login")
        self.assertEqual(login_page.status_code, 200)
        login_token = self._extract_csrf_token(login_page.data)

        rejected = self.client.post(
            "/login",
            data={
                "_csrf_token": login_token,
                "account_type": "teacher",
                "username": "admin",
                "password": "wrong-password",
            },
        )
        self.assertIn(b"Invalid username, password, or account type", rejected.data)

        login_page = self.client.get("/login")
        login_token = self._extract_csrf_token(login_page.data)
        accepted = self.client.post(
            "/login",
            data={
                "_csrf_token": login_token,
                "account_type": "teacher",
                "username": "admin",
                "password": "secure-pass-123",
            },
        )
        self.assertEqual(accepted.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_protected_post_rejects_missing_csrf_token(self) -> None:
        response = self.client.post(
            "/students/add",
            data={"name": "Unsafe", "roll_no": "WEB-9", "class_name": "10-C"},
        )
        self.assertEqual(response.status_code, 400)

    def test_setup_password_is_stored_as_a_hash(self) -> None:
        user = self.database.get_user_by_username("admin")
        self.assertNotEqual(user["password_hash"], "secure-pass-123")
        self.assertTrue(user["password_hash"].startswith("scrypt:"))
        self.assertEqual(user["role"], "teacher")

    def test_student_registration_login_and_read_only_access(self) -> None:
        self._post("/logout", {}, follow_redirects=True)
        registration_page = self.client.get("/student/register")
        registration_token = self._extract_csrf_token(registration_page.data)
        registration_response = self.client.post(
            "/student/register",
            data={
                "_csrf_token": registration_token,
                "roll_no": "WEB-1",
                "enrollment_code": self.enrollment_code,
                "username": "student1",
                "password": "student-pass-123",
                "confirm_password": "student-pass-123",
            },
        )
        self.assertEqual(registration_response.status_code, 302)
        self.assertTrue(
            self.client.get("/student").data.find(b"Demo Student") >= 0
        )
        self.assertEqual(self.client.get("/").status_code, 302)
        self.assertEqual(
            self.client.get(f"/students/{self.student_id}").status_code, 403
        )
        self.assertEqual(self.client.get("/teachers").status_code, 403)

        self._logout_student()
        login_page = self.client.get("/login")
        login_token = self._extract_csrf_token(login_page.data)
        wrong_type = self.client.post(
            "/login",
            data={
                "_csrf_token": login_token,
                "account_type": "teacher",
                "username": "student1",
                "password": "student-pass-123",
            },
        )
        self.assertIn(b"Invalid username, password, or account type", wrong_type.data)

    def test_student_registration_requires_existing_roll_number_and_is_unique(self) -> None:
        self._logout_student()
        registration_page = self.client.get("/student/register")
        token = self._extract_csrf_token(registration_page.data)
        missing_roll = self.client.post(
            "/student/register",
            data={
                "_csrf_token": token,
                "roll_no": "UNKNOWN",
                "enrollment_code": "bad-code",
                "username": "student2",
                "password": "student-pass-123",
                "confirm_password": "student-pass-123",
            },
            follow_redirects=True,
        )
        self.assertIn(b"No student has that roll number", missing_roll.data)

        registration_page = self.client.get("/student/register")
        token = self._extract_csrf_token(registration_page.data)
        created = self.client.post(
            "/student/register",
            data={
                "_csrf_token": token,
                "roll_no": "WEB-1",
                "enrollment_code": "bad-code",
                "username": "student2",
                "password": "student-pass-123",
                "confirm_password": "student-pass-123",
            },
        )
        self.assertIn(b"Invalid or expired student registration code", created.data)

        registration_page = self.client.get("/student/register")
        token = self._extract_csrf_token(registration_page.data)
        created = self.client.post(
            "/student/register",
            data={
                "_csrf_token": token,
                "roll_no": "WEB-1",
                "enrollment_code": self.enrollment_code,
                "username": "student2",
                "password": "student-pass-123",
                "confirm_password": "student-pass-123",
            },
        )
        self.assertEqual(created.status_code, 302)
        self._logout_student()
        registration_page = self.client.get("/student/register")
        token = self._extract_csrf_token(registration_page.data)
        duplicate = self.client.post(
            "/student/register",
            data={
                "_csrf_token": token,
                "roll_no": "WEB-1",
                "enrollment_code": self.enrollment_code,
                "username": "student3",
                "password": "student-pass-123",
                "confirm_password": "student-pass-123",
            },
            follow_redirects=True,
        )
        self.assertIn(b"already registered", duplicate.data)

    def test_teacher_can_create_another_teacher_account(self) -> None:
        response = self._post(
            "/teachers",
            data={"username": "teacher2", "password": "another-pass-123"},
        )
        self.assertEqual(response.status_code, 302)
        teacher = self.database.get_user_by_username("teacher2")
        self.assertEqual(teacher["role"], "teacher")
        self.assertNotEqual(teacher["password_hash"], "another-pass-123")


if __name__ == "__main__":
    unittest.main()
