from getpass import getpass

from werkzeug.security import generate_password_hash

from database import StudentDatabase


def main() -> None:
    database = StudentDatabase()
    teachers = database.get_teacher_users()
    if not teachers:
        print("No teacher accounts were found in this project's database.")
        return

    print("Teacher accounts:")
    for teacher in teachers:
        print(f"- {teacher['username']}")

    username = input("Teacher username to reset: ").strip()
    is_teacher = any(
        teacher["username"].casefold() == username.casefold()
        for teacher in teachers
    )
    if not is_teacher:
        print("That username is not a teacher account. No changes were made.")
        return

    password = getpass("New password (at least 8 characters): ")
    if len(password) < 8:
        print("Password must be at least 8 characters. No changes were made.")
        return

    confirmation = getpass("Confirm new password: ")
    if password != confirmation:
        print("Passwords do not match. No changes were made.")
        return

    if database.update_teacher_password(
        username, generate_password_hash(password)
    ):
        print("Teacher password updated. Sign in using the Teacher account type.")
    else:
        print("Teacher account was not found. No changes were made.")


if __name__ == "__main__":
    main()
