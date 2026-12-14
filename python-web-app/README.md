# Student Management System

A Python project for managing students, attendance and marks using SQLite. It includes a browser-based local web app and a console version.

## Features

- Add, view, update, search and delete students
- Store student branch and semester
- Store student records in SQLite
- Record and view attendance
- Calculate attendance percentage
- Add and view subject-wise marks
- Prevent duplicate roll numbers
- Run the web interface locally in a browser

## Run

Install dependencies once:

```powershell
py -m pip install -r requirements.txt
```

Run the web app:

```powershell
py web_app.py
```

Open http://127.0.0.1:5000 in your browser. The app uses the local `students.db` file.
On the first visit, create a teacher account. Teachers can add other teacher accounts from the **Teachers** page and manage student records. When adding a student, the app creates a one-time registration code; share it privately with that student. For existing students, teachers can generate a code on the **Teachers** page. Students register with their roll number and code, then log in using the **Student** account type to view only their own attendance and marks. Each code works once and each roll number can be linked to one student account.

To securely reset a teacher password from the project folder, run `py reset_teacher_password.py` in the VS Code terminal. Choose the teacher username and enter a new password twice; password input is hidden, and student accounts/records are unchanged.

To run the original console app instead, use `py main.py`.
