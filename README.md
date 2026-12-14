# Student Management System

A Python-based student management project with a browser-based Flask app and a console version. The web app supports separate teacher and student accounts, student profiles, attendance, and marks, with data stored locally in SQLite.

## Run the web app

From this repository folder, open a terminal and run:

```powershell
cd python-web-app
py -m pip install -r requirements.txt
py web_app.py
```

Then open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser. On first launch, create a teacher account. The app creates its local `students.db` file automatically; database files are not included in this repository.

For setup details, student registration, password reset, and console-app instructions, see the [Python app README](./python-web-app/README.md).
