
from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "campuspix_dev_secret_change_later"

DATABASE = "campuspix.db"

# Demo accounts for college project testing
DEPARTMENT_ACCOUNTS = [
    ("Maintenance Head", "maintenance@campuspix.local",
     "Maint@123", "Maintenance Department"),
    ("Electrical Head", "electrical@campuspix.local",
     "Elect@123", "Electrical Department"),
    ("IT Head", "it@campuspix.local",
     "IT@12345", "IT Department"),
    ("Transport Head", "transport@campuspix.local",
     "Trans@123", "Transport Department"),
    ("Event Coordinator", "events@campuspix.local",
     "Event@123", "Event Coordinator"),
    ("Administration", "admin@campuspix.local",
     "Admin@123", "Main Administration")
]


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def create_tables():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            student_id TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            department TEXT NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            request_type TEXT NOT NULL,
            category TEXT NOT NULL,
            description TEXT NOT NULL,
            assigned_department TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS department_users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            department TEXT NOT NULL
        )
    """)

    # Add response column to an existing requests table
    columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(requests)").fetchall()
    ]

    if "response" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN response TEXT")

    # Create demo department accounts if they don't already exist
    for name, email, password, department in DEPARTMENT_ACCOUNTS:
        existing = conn.execute(
            "SELECT id FROM department_users WHERE email = ?",
            (email,)
        ).fetchone()

        if not existing:
            conn.execute("""
                INSERT INTO department_users
                (name, email, password, department)
                VALUES (?, ?, ?, ?)
            """, (
                name,
                email,
                generate_password_hash(password),
                department
            ))

    conn.commit()
    conn.close()


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"].strip()
        student_id = request.form["student_id"].strip()
        email = request.form["email"].strip().lower()
        department = request.form["department"]
        password = request.form["password"]

        if len(password) < 8:
            flash("Password must contain at least 8 characters.")
            return redirect(url_for("register"))

        conn = get_db()

        try:
            conn.execute("""
                INSERT INTO students
                (name, student_id, email, department, password)
                VALUES (?, ?, ?, ?, ?)
            """, (
                name, student_id, email, department,
                generate_password_hash(password)
            ))

            conn.commit()
            flash("Registration successful! Please login.")
            return redirect(url_for("login"))

        except sqlite3.IntegrityError:
            flash("Student ID or email already registered.")

        finally:
            conn.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_db()
        student = conn.execute(
            "SELECT * FROM students WHERE email = ?", (email,)
        ).fetchone()
        conn.close()

        if student and check_password_hash(student["password"], password):
            session.clear()
            session["student_id"] = student["id"]
            session["student_name"] = student["name"]
            return redirect(url_for("student_dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


@app.route("/student-dashboard")
def student_dashboard():
    if "student_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (session["student_id"],)
    ).fetchone()
    conn.close()

    return render_template("student_dashboard.html", student=student)


@app.route("/submit-request", methods=["GET", "POST"])
def submit_request():
    if "student_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        request_type = request.form["request_type"]
        category = request.form["category"]
        description = request.form["description"].strip()

        routing = {
            "Issue": {
                "Cleaning": "Maintenance Department",
                "Infrastructure": "Maintenance Department",
                "Electrical": "Electrical Department",
                "Water": "Maintenance Department",
                "Wi-Fi": "IT Department",
                "Transport": "Transport Department",
                "Other": "Main Administration"
            },
            "Event": {
                "Event Proposal": "Event Coordinator",
                "Event Permission": "Event Coordinator",
                "Event Facilities": "Maintenance Department",
                "Other Event": "Main Administration"
            }
        }

        assigned_department = routing.get(request_type, {}).get(category)

        if not assigned_department or not description:
            flash("Please enter a description and select a valid category.")
            return redirect(url_for("submit_request"))

        conn = get_db()
        conn.execute("""
            INSERT INTO requests
            (student_id, request_type, category, description,
             assigned_department)
            VALUES (?, ?, ?, ?, ?)
        """, (
            session["student_id"], request_type, category,
            description, assigned_department
        ))
        conn.commit()
        conn.close()

        flash("Your request has been submitted successfully!")
        return redirect(url_for("my_requests"))

    return render_template("submit_request.html")


@app.route("/my-requests")
def my_requests():
    if "student_id" not in session:
        return redirect(url_for("login"))

    conn = get_db()
    requests = conn.execute("""
        SELECT * FROM requests
        WHERE student_id = ?
        ORDER BY created_at DESC
    """, (session["student_id"],)).fetchall()
    conn.close()

    return render_template("my_requests.html", requests=requests)


# Department Head Login
@app.route("/department-login", methods=["GET", "POST"])
def department_login():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        conn = get_db()
        head = conn.execute(
            "SELECT * FROM department_users WHERE email = ?",
            (email,)
        ).fetchone()
        conn.close()

        if head and check_password_hash(head["password"], password):
            session.clear()
            session["head_id"] = head["id"]
            session["head_name"] = head["name"]
            session["head_department"] = head["department"]

            return redirect(url_for("department_dashboard"))

        flash("Invalid department login details.")

    return render_template("department_login.html")


# Department-specific Dashboard
@app.route("/department-dashboard")
def department_dashboard():
    if "head_id" not in session:
        return redirect(url_for("department_login"))

    conn = get_db()
    requests = conn.execute("""
        SELECT requests.*, students.name AS student_name,
               students.student_id AS college_student_id
        FROM requests
        JOIN students ON requests.student_id = students.id
        WHERE requests.assigned_department = ?
        ORDER BY requests.created_at DESC
    """, (session["head_department"],)).fetchall()
    conn.close()

    return render_template(
        "department_dashboard.html",
        requests=requests,
        department=session["head_department"],
        head_name=session["head_name"]
    )


# Department Head updates a request
@app.route("/update-request/<int:request_id>", methods=["POST"])
def update_request(request_id):
    if "head_id" not in session:
        return redirect(url_for("department_login"))

    status = request.form["status"]
    response = request.form["response"].strip()

    if status not in ["Pending", "In Progress", "Resolved"]:
        flash("Invalid status.")
        return redirect(url_for("department_dashboard"))

    conn = get_db()

    # Only allow the assigned department to update its own requests
    result = conn.execute("""
        UPDATE requests
        SET status = ?, response = ?
        WHERE id = ? AND assigned_department = ?
    """, (
        status, response, request_id, session["head_department"]
    ))

    conn.commit()
    conn.close()

    if result.rowcount:
        flash("Request updated successfully!")
    else:
        flash("Request not found or not assigned to your department.")

    return redirect(url_for("department_dashboard"))


@app.route("/department-logout")
def department_logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


if __name__ == "__main__":
    create_tables()
    app.run(debug=True)
