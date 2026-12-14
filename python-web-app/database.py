import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional


class StudentDatabase:
    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        self.db_path = Path(db_path or Path(__file__).with_name("students.db"))
        self._initialize_database()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize_database(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    roll_no TEXT NOT NULL UNIQUE,
                    class_name TEXT NOT NULL,
                    email TEXT,
                    phone TEXT,
                    branch TEXT NOT NULL DEFAULT '',
                    semester TEXT NOT NULL DEFAULT '',
                    enrollment_code_hash TEXT
                );

                CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    present INTEGER NOT NULL CHECK (present IN (0, 1)),
                    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                    UNIQUE(student_id, date)
                );

                CREATE TABLE IF NOT EXISTS marks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id INTEGER NOT NULL,
                    subject TEXT NOT NULL,
                    score REAL NOT NULL CHECK (score >= 0),
                    max_score REAL NOT NULL CHECK (max_score > 0),
                    exam_date TEXT NOT NULL,
                    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS app_users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'teacher',
                    student_id INTEGER UNIQUE REFERENCES students(id) ON DELETE CASCADE
                );
                """
            )

            student_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(students)")
            }
            if "enrollment_code_hash" not in student_columns:
                connection.execute(
                    "ALTER TABLE students ADD COLUMN enrollment_code_hash TEXT"
                )
            if "branch" not in student_columns:
                connection.execute(
                    "ALTER TABLE students ADD COLUMN branch TEXT NOT NULL DEFAULT ''"
                )
            if "semester" not in student_columns:
                connection.execute(
                    "ALTER TABLE students ADD COLUMN semester TEXT NOT NULL DEFAULT ''"
                )

            user_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(app_users)")
            }
            if "role" not in user_columns:
                connection.execute(
                    "ALTER TABLE app_users ADD COLUMN role TEXT NOT NULL DEFAULT 'teacher'"
                )
            if "student_id" not in user_columns:
                connection.execute(
                    "ALTER TABLE app_users ADD COLUMN student_id INTEGER "
                    "REFERENCES students(id) ON DELETE CASCADE"
                )
            connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_app_users_student_id "
                "ON app_users(student_id) WHERE student_id IS NOT NULL"
            )

    def has_users(self) -> bool:
        with self._connection() as connection:
            return connection.execute(
                "SELECT EXISTS(SELECT 1 FROM app_users)"
            ).fetchone()[0] == 1

    def create_user(self, username: str, password_hash: str,
                    role: str = "teacher", student_id: Optional[int] = None) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO app_users (username, password_hash, role, student_id)
                VALUES (?, ?, ?, ?)
                """,
                (username.strip(), password_hash, role, student_id),
            )
            return cursor.lastrowid

    def get_user_by_username(self, username: str) -> Optional[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                """
                SELECT id, username, password_hash, role, student_id
                FROM app_users WHERE username = ?
                """,
                (username.strip(),),
            ).fetchone()

    def get_teacher_users(self) -> list[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                "SELECT id, username FROM app_users WHERE role = 'teacher' "
                "ORDER BY username COLLATE NOCASE"
            ).fetchall()

    def update_teacher_password(self, username: str, password_hash: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE app_users
                SET password_hash = ?
                WHERE username = ? COLLATE NOCASE AND role = 'teacher'
                """,
                (password_hash, username.strip()),
            )
            return cursor.rowcount > 0

    def get_students_for_enrollment(self) -> list[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                """
                SELECT students.id, students.name, students.roll_no,
                       students.branch, students.semester,
                       EXISTS(
                           SELECT 1 FROM app_users
                           WHERE app_users.student_id = students.id
                       ) AS account_registered
                FROM students
                ORDER BY students.name COLLATE NOCASE
                """
            ).fetchall()

    def set_student_enrollment_code(self, student_id: int,
                                    code_hash: str) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE students
                SET enrollment_code_hash = ?
                WHERE id = ?
                  AND NOT EXISTS (
                      SELECT 1 FROM app_users
                      WHERE app_users.student_id = students.id
                  )
                """,
                (code_hash, student_id),
            )
            return cursor.rowcount > 0

    def get_student_by_roll_no(self, roll_no: str) -> Optional[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                "SELECT * FROM students WHERE roll_no = ? COLLATE NOCASE",
                (roll_no.strip(),),
            ).fetchone()

    def student_has_account(self, student_id: int) -> bool:
        with self._connection() as connection:
            return connection.execute(
                "SELECT EXISTS(SELECT 1 FROM app_users WHERE student_id = ?)",
                (student_id,),
            ).fetchone()[0] == 1

    def register_student_user(self, roll_no: str, username: str,
                              password_hash: str,
                              enrollment_code_hash: str) -> tuple[Optional[int], str]:
        with self._connection() as connection:
            student = connection.execute(
                """
                SELECT id, enrollment_code_hash
                FROM students WHERE roll_no = ? COLLATE NOCASE
                """,
                (roll_no.strip(),),
            ).fetchone()
            if student is None:
                return None, "student_not_found"

            existing_user = connection.execute(
                "SELECT id FROM app_users WHERE student_id = ?",
                (student["id"],),
            ).fetchone()
            if existing_user is not None:
                return None, "student_already_registered"

            if (
                student["enrollment_code_hash"] is None
                or student["enrollment_code_hash"] != enrollment_code_hash
            ):
                return None, "invalid_enrollment_code"

            username_user = connection.execute(
                "SELECT id FROM app_users WHERE username = ?",
                (username.strip(),),
            ).fetchone()
            if username_user is not None:
                return None, "username_taken"

            code_cursor = connection.execute(
                """
                UPDATE students
                SET enrollment_code_hash = NULL
                WHERE id = ? AND enrollment_code_hash = ?
                """,
                (student["id"], enrollment_code_hash),
            )
            if code_cursor.rowcount != 1:
                return None, "invalid_enrollment_code"

            cursor = connection.execute(
                """
                INSERT INTO app_users (username, password_hash, role, student_id)
                VALUES (?, ?, 'student', ?)
                """,
                (username.strip(), password_hash, student["id"]),
            )
            return cursor.lastrowid, "created"

    def get_student_account_profile(self, student_id: int) -> Optional[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                "SELECT * FROM students WHERE id = ?", (student_id,)
            ).fetchone()

    def add_student(self, name: str, roll_no: str, class_name: str,
                    email: str = "", phone: str = "",
                    enrollment_code_hash: Optional[str] = None,
                    branch: str = "", semester: str = "") -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO students (
                    name, roll_no, class_name, email, phone, enrollment_code_hash,
                    branch, semester
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name.strip(), roll_no.strip(), class_name.strip(),
                 email.strip(), phone.strip(), enrollment_code_hash,
                 branch.strip(), semester.strip()),
            )
            return cursor.lastrowid

    def get_all_students(self) -> list[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                "SELECT * FROM students ORDER BY name COLLATE NOCASE"
            ).fetchall()

    def get_student(self, student_id: int) -> Optional[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                "SELECT * FROM students WHERE id = ?", (student_id,)
            ).fetchone()

    def search_students(self, keyword: str) -> list[sqlite3.Row]:
        search = f"%{keyword.strip()}%"
        with self._connection() as connection:
            return connection.execute(
                """
                SELECT * FROM students
                WHERE name LIKE ? COLLATE NOCASE
                   OR roll_no LIKE ? COLLATE NOCASE
                   OR class_name LIKE ? COLLATE NOCASE
                   OR branch LIKE ? COLLATE NOCASE
                   OR semester LIKE ? COLLATE NOCASE
                ORDER BY name COLLATE NOCASE
                """,
                (search, search, search, search, search),
            ).fetchall()

    def update_student(self, student_id: int, name: str, roll_no: str,
                       class_name: str, email: str = "",
                       phone: str = "", branch: str = "",
                       semester: str = "") -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE students
                SET name = ?, roll_no = ?, class_name = ?, email = ?, phone = ?,
                    branch = ?, semester = ?
                WHERE id = ?
                """,
                (name.strip(), roll_no.strip(), class_name.strip(),
                 email.strip(), phone.strip(), branch.strip(), semester.strip(),
                 student_id),
            )
            return cursor.rowcount > 0

    def delete_student(self, student_id: int) -> bool:
        with self._connection() as connection:
            cursor = connection.execute(
                "DELETE FROM students WHERE id = ?", (student_id,)
            )
            return cursor.rowcount > 0

    def mark_attendance(self, student_id: int, date: str,
                        present: bool) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO attendance (student_id, date, present)
                VALUES (?, ?, ?)
                ON CONFLICT(student_id, date)
                DO UPDATE SET present = excluded.present
                """,
                (student_id, date, 1 if present else 0),
            )

    def get_attendance(self, student_id: int) -> list[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                """
                SELECT date, present
                FROM attendance
                WHERE student_id = ?
                ORDER BY date DESC
                """,
                (student_id,),
            ).fetchall()

    def get_attendance_summary(self, student_id: int) -> tuple[int, int]:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(present) AS present
                FROM attendance
                WHERE student_id = ?
                """,
                (student_id,),
            ).fetchone()
            total = row["total"] or 0
            present = row["present"] or 0
            return total, present

    def add_mark(self, student_id: int, subject: str, score: float,
                 max_score: float, exam_date: str) -> int:
        with self._connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO marks (student_id, subject, score, max_score, exam_date)
                VALUES (?, ?, ?, ?, ?)
                """,
                (student_id, subject.strip(), score, max_score, exam_date),
            )
            return cursor.lastrowid

    def get_marks(self, student_id: int) -> list[sqlite3.Row]:
        with self._connection() as connection:
            return connection.execute(
                """
                SELECT subject, score, max_score, exam_date
                FROM marks
                WHERE student_id = ?
                ORDER BY exam_date DESC
                """,
                (student_id,),
            ).fetchall()
