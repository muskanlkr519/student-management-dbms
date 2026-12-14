import sqlite3
import tempfile
import unittest
from pathlib import Path

from database import StudentDatabase
from werkzeug.security import check_password_hash, generate_password_hash


class StudentDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        db_path = Path(temporary_directory.name) / "test.db"
        self.database = StudentDatabase(db_path)

    def test_add_search_update_and_delete_student(self) -> None:
        student_id = self.database.add_student(
            "Rahul Sharma", "101", "10-A", "rahul@example.com", "1234567890"
        )

        results = self.database.search_students("Rahul")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["id"], student_id)

        updated = self.database.update_student(
            student_id, "Rahul Kumar", "101", "10-A", "", ""
        )
        self.assertTrue(updated)
        self.assertEqual(self.database.get_student(student_id)["name"], "Rahul Kumar")

        self.assertTrue(self.database.delete_student(student_id))
        self.assertIsNone(self.database.get_student(student_id))

    def test_attendance_and_marks(self) -> None:
        student_id = self.database.add_student("Priya Singh", "102", "10-B")

        self.database.mark_attendance(student_id, "2026-12-14", True)
        self.database.mark_attendance(student_id, "2026-12-15", False)

        total, present = self.database.get_attendance_summary(student_id)
        self.assertEqual((total, present), (2, 1))

        self.database.add_mark(student_id, "Math", 85, 100, "2026-12-14")
        marks = self.database.get_marks(student_id)
        self.assertEqual(len(marks), 1)
        self.assertEqual(marks[0]["score"], 85)

    def test_existing_database_is_migrated_without_losing_teacher_account(self) -> None:
        legacy_path = self.database.db_path.parent / "legacy.db"
        connection = sqlite3.connect(legacy_path)
        try:
            connection.execute(
                """
                CREATE TABLE students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    roll_no TEXT NOT NULL UNIQUE,
                    class_name TEXT NOT NULL,
                    email TEXT,
                    phone TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE app_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "INSERT INTO app_users (username, password_hash) VALUES (?, ?)",
                ("existing-teacher", "existing-hash"),
            )
            connection.commit()
        finally:
            connection.close()

        migrated_database = StudentDatabase(legacy_path)
        teacher = migrated_database.get_user_by_username("existing-teacher")
        self.assertEqual(teacher["role"], "teacher")
        self.assertIsNone(teacher["student_id"])

    def test_teacher_password_reset_changes_hash_without_touching_student_records(self) -> None:
        student_id = self.database.add_student("Test Student", "RESET-1", "A")
        old_hash = generate_password_hash("old-password-123")
        self.database.create_user("teacher-reset", old_hash, role="teacher")
        self.database.create_user(
            "student-reset",
            generate_password_hash("student-password-123"),
            role="student",
            student_id=student_id,
        )

        new_password = "new-password-456"
        self.assertTrue(
            self.database.update_teacher_password(
                "TEACHER-RESET", generate_password_hash(new_password)
            )
        )
        teacher = self.database.get_user_by_username("teacher-reset")
        student = self.database.get_user_by_username("student-reset")
        self.assertTrue(check_password_hash(teacher["password_hash"], new_password))
        self.assertEqual(student["role"], "student")
        self.assertEqual(self.database.get_student(student_id)["name"], "Test Student")
        self.assertFalse(
            self.database.update_teacher_password(
                "student-reset", generate_password_hash("not-a-teacher")
            )
        )


if __name__ == "__main__":
    unittest.main()
