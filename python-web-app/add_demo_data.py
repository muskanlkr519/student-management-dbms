from database import StudentDatabase


def add_demo_data() -> None:
    database = StudentDatabase()

    students = [
        ("Aarav Sharma", "101", "10-A", "aarav@example.com", "9876543210", "Computer Science", "3rd"),
        ("Priya Singh", "102", "10-A", "priya@example.com", "9876501234", "Information Technology", "2nd"),
        ("Rahul Kumar", "103", "10-B", "rahul@example.com", "9876512345", "Electronics", "4th"),
        ("Anjali Verma", "104", "10-B", "anjali@example.com", "9876523456", "Mechanical", "1st"),
    ]

    student_ids = []
    for name, roll_no, class_name, email, phone, branch, semester in students:
        try:
            student_id = database.add_student(
                name, roll_no, class_name, email, phone,
                branch=branch, semester=semester
            )
            student_ids.append(student_id)
            print(f"Added: {name} (ID: {student_id})")
        except Exception as error:
            print(f"Skipped {name}: {error}")

    attendance_dates = [
        "2026-12-10",
        "2026-12-11",
        "2026-12-12",
        "2026-12-13",
        "2026-12-14",
    ]

    for index, student_id in enumerate(student_ids):
        for day_index, attendance_date in enumerate(attendance_dates):
            database.mark_attendance(
                student_id,
                attendance_date,
                present=(day_index + index) % 5 != 4,
            )

    if student_ids:
        database.add_mark(student_ids[0], "Mathematics", 88, 100, "2026-12-14")
        database.add_mark(student_ids[0], "Science", 92, 100, "2026-12-13")
        database.add_mark(student_ids[1], "Mathematics", 79, 100, "2026-12-14")
        database.add_mark(student_ids[1], "English", 85, 100, "2026-12-12")
        database.add_mark(student_ids[2], "Science", 74, 100, "2026-12-13")

    print("\nDemo data setup complete.")


if __name__ == "__main__":
    add_demo_data()
