from datetime import date
import sqlite3

from database import StudentDatabase


def read_int(prompt: str) -> int:
    while True:
        try:
            return int(input(prompt).strip())
        except ValueError:
            print("Please enter a valid number.")


def read_float(prompt: str) -> float:
    while True:
        try:
            value = float(input(prompt).strip())
            if value < 0:
                raise ValueError
            return value
        except ValueError:
            print("Please enter a valid positive number.")


def read_required(prompt: str) -> str:
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("This field cannot be empty.")


def print_students(students: list[sqlite3.Row]) -> None:
    if not students:
        print("\nNo students found.")
        return

    print("\nID | Name | Roll No | Branch | Semester | Class | Email | Phone")
    print("-" * 105)
    for student in students:
        print(
            f"{student['id']} | {student['name']} | {student['roll_no']} | "
            f"{student['branch']} | {student['semester']} | "
            f"{student['class_name']} | {student['email']} | {student['phone']}"
        )


def add_student(database: StudentDatabase) -> None:
    name = read_required("Name: ")
    roll_no = read_required("Roll number: ")
    branch = read_required("Branch: ")
    semester = read_required("Semester: ")
    class_name = read_required("Class: ")
    email = input("Email (optional): ").strip()
    phone = input("Phone (optional): ").strip()

    try:
        student_id = database.add_student(
            name, roll_no, class_name, email, phone,
            branch=branch, semester=semester
        )
        print(f"\nStudent added successfully. ID: {student_id}")
    except sqlite3.IntegrityError:
        print("\nA student with this roll number already exists.")


def view_students(database: StudentDatabase) -> None:
    print_students(database.get_all_students())


def update_student(database: StudentDatabase) -> None:
    student_id = read_int("Student ID: ")
    student = database.get_student(student_id)
    if not student:
        print("\nStudent not found.")
        return

    print("Press Enter to keep the existing value.")
    name = input(f"Name [{student['name']}]: ").strip() or student["name"]
    roll_no = input(f"Roll number [{student['roll_no']}]: ").strip() or student["roll_no"]
    branch = input(f"Branch [{student['branch']}]: ").strip() or student["branch"]
    semester = input(f"Semester [{student['semester']}]: ").strip() or student["semester"]
    class_name = input(f"Class [{student['class_name']}]: ").strip() or student["class_name"]
    email = input(f"Email [{student['email']}]: ").strip() or student["email"]
    phone = input(f"Phone [{student['phone']}]: ").strip() or student["phone"]

    try:
        if database.update_student(
            student_id, name, roll_no, class_name, email, phone, branch, semester
        ):
            print("\nStudent updated successfully.")
        else:
            print("\nStudent not found.")
    except sqlite3.IntegrityError:
        print("\nThis roll number is already used by another student.")


def delete_student(database: StudentDatabase) -> None:
    student_id = read_int("Student ID: ")
    if not database.get_student(student_id):
        print("\nStudent not found.")
        return
    confirmation = input("Delete this student? (y/n): ").strip().lower()
    if confirmation == "y":
        database.delete_student(student_id)
        print("\nStudent deleted successfully.")
    else:
        print("\nDeletion cancelled.")


def search_students(database: StudentDatabase) -> None:
    keyword = read_required("Search by name, roll number or class: ")
    print_students(database.search_students(keyword))


def manage_attendance(database: StudentDatabase) -> None:
    student_id = read_int("Student ID: ")
    if not database.get_student(student_id):
        print("\nStudent not found.")
        return

    attendance_date = input("Date (YYYY-MM-DD) [today]: ").strip()
    if not attendance_date:
        attendance_date = date.today().isoformat()

    try:
        date.fromisoformat(attendance_date)
    except ValueError:
        print("\nInvalid date format.")
        return

    status = input("Present? (y/n): ").strip().lower()
    if status not in {"y", "n"}:
        print("\nPlease enter y or n.")
        return

    database.mark_attendance(student_id, attendance_date, status == "y")
    print("\nAttendance saved.")

    rows = database.get_attendance(student_id)
    total, present = database.get_attendance_summary(student_id)
    percentage = (present / total * 100) if total else 0
    print(f"Attendance summary: {present}/{total} present ({percentage:.1f}%)")

    if rows:
        print("Recent records:")
        for row in rows[:10]:
            print(f"{row['date']} - {'Present' if row['present'] else 'Absent'}")


def manage_marks(database: StudentDatabase) -> None:
    student_id = read_int("Student ID: ")
    if not database.get_student(student_id):
        print("\nStudent not found.")
        return

    print("\n1. Add marks")
    print("2. View marks")
    choice = input("Choose an option: ").strip()

    if choice == "1":
        subject = read_required("Subject: ")
        score = read_float("Score: ")
        max_score = read_float("Maximum score: ")
        if score > max_score:
            print("\nScore cannot be greater than maximum score.")
            return

        exam_date = input("Exam date (YYYY-MM-DD) [today]: ").strip()
        if not exam_date:
            exam_date = date.today().isoformat()
        try:
            date.fromisoformat(exam_date)
        except ValueError:
            print("\nInvalid date format.")
            return

        database.add_mark(student_id, subject, score, max_score, exam_date)
        print("\nMarks added successfully.")
    elif choice == "2":
        marks = database.get_marks(student_id)
        if not marks:
            print("\nNo marks found.")
            return

        print("\nSubject | Score | Percentage | Exam Date")
        print("-" * 50)
        for mark in marks:
            percentage = mark["score"] / mark["max_score"] * 100
            print(
                f"{mark['subject']} | {mark['score']}/{mark['max_score']} | "
                f"{percentage:.1f}% | {mark['exam_date']}"
            )
    else:
        print("\nInvalid option.")


def show_menu() -> None:
    print("\n===== Student Management System =====")
    print("1. Add student")
    print("2. View all students")
    print("3. Search students")
    print("4. Update student")
    print("5. Delete student")
    print("6. Mark/view attendance")
    print("7. Add/view marks")
    print("8. Exit")


def main() -> None:
    database = StudentDatabase()
    actions = {
        "1": add_student,
        "2": view_students,
        "3": search_students,
        "4": update_student,
        "5": delete_student,
        "6": manage_attendance,
        "7": manage_marks,
    }

    while True:
        show_menu()
        choice = input("Choose an option: ").strip()
        if choice == "8":
            print("\nGoodbye!")
            break
        action = actions.get(choice)
        if action:
            action(database)
        else:
            print("\nInvalid option.")


if __name__ == "__main__":
    main()
