"""
app.py - Campus Library Desk
A small Flask web app for borrowing and returning library books.

Two separate areas:
    /student/...    only students can open these pages
    /librarian/...  only the librarian can open these pages
"""
from datetime import date, datetime, timedelta

from flask import Flask, flash, redirect, render_template, request, session, url_for

from database import get_connection, setup_database

app = Flask(__name__)
app.secret_key = "campus-library-demo-key"   # needed by Flask to protect the session

# ---------- Library rules (change them here, in one place) ----------
MAX_BOOKS = 3                # most books one student can hold
LOAN_DAYS = 7                # days from issue date to due date
FINE_PER_DAY = 2             # Rs. per late day
MAX_FINE = 50                # Rs. limit per book
MAX_FAILED_ATTEMPTS = 3      # wrong passwords before the account is blocked
MAX_COPIES = 100             # most copies the librarian can add for one book
DATE_FORMAT = "%Y-%m-%d"

setup_database()             # make sure the database exists before any page opens


# ======================= Small helper functions =======================

def get_today():
    """Return today's date."""
    return date.today()


def text_to_date(text):
    """Turn '2026-11-28' (text from the database) into a date object."""
    return datetime.strptime(text, DATE_FORMAT).date()


def home_page_for(role):
    """Return the dashboard address that belongs to a role."""
    if role == "librarian":
        return url_for("librarian_dashboard")
    return url_for("student_dashboard")


def check_access(required_role):
    """
    Guard for every protected page.
    Returns a redirect if the visitor must not see the page, otherwise None.
    """
    if "username" not in session:
        flash("Please log in to continue.", "error")
        return redirect(url_for("login"))
    if session["role"] != required_role:
        flash("You do not have permission to open that page.", "error")
        return redirect(home_page_for(session["role"]))
    return None


@app.context_processor
def add_pending_count():
    """Give every template the number of pending returns (only the librarian sees it)."""
    count = 0
    if session.get("role") == "librarian":
        count = count_pending_returns()
    return {"pending_count": count}


@app.after_request
def stop_page_caching(response):
    """Ask the browser not to keep pages, so the Back button cannot show them after logout."""
    response.headers["Cache-Control"] = "no-store"
    return response


# ======================= Library rules =======================

def calculate_fine(due_date, return_date):
    """Rs. 2 for every day after the due date, never more than Rs. 50 per book."""
    days_late = (return_date - due_date).days
    if days_late <= 0:
        return 0
    return min(days_late * FINE_PER_DAY, MAX_FINE)


def is_overdue(due_date_text):
    """A book is overdue when today is later than its due date."""
    return get_today() > text_to_date(due_date_text)


def add_status(rows):
    """Turn database rows into dictionaries and add 'overdue' and 'fine_so_far' to each."""
    result = []
    for row in rows:
        book = dict(row)
        book["overdue"] = book["return_date"] is None and is_overdue(book["due_date"])
        book["fine_so_far"] = 0
        if book["overdue"]:
            book["fine_so_far"] = calculate_fine(text_to_date(book["due_date"]), get_today())
        result.append(book)
    return result


# ======================= Database functions =======================

def check_login(username, password):
    """
    Check a login attempt.
    Returns (user, None) on success or (None, error_message) on failure.
    Three wrong passwords in a row block the account.
    """
    connection = get_connection()
    user = connection.execute(
        "SELECT * FROM users WHERE username = ?", (username,)).fetchone()

    if user is None:
        connection.close()
        return None, "Invalid username or password"

    if user["failed_attempts"] >= MAX_FAILED_ATTEMPTS:
        connection.close()
        return None, "Account blocked after 3 failed attempts"

    if user["password"] == password:
        connection.execute("UPDATE users SET failed_attempts = 0 WHERE id = ?", (user["id"],))
        connection.commit()
        connection.close()
        return user, None

    # Wrong password: count it
    attempts = user["failed_attempts"] + 1
    connection.execute("UPDATE users SET failed_attempts = ? WHERE id = ?", (attempts, user["id"]))
    connection.commit()
    connection.close()

    if attempts >= MAX_FAILED_ATTEMPTS:
        return None, "Account blocked after 3 failed attempts"
    attempts_left = MAX_FAILED_ATTEMPTS - attempts
    return None, f"Invalid username or password ({attempts_left} attempts left)"


def get_all_books():
    """Return every book in the catalogue."""
    connection = get_connection()
    books = connection.execute(
        "SELECT * FROM books WHERE removed = 0 ORDER BY book_id").fetchall()
    connection.close()
    return books


def get_held_books(username):
    """Books this student has borrowed and not returned yet."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT issued_books.*, books.title, books.author "
        "FROM issued_books JOIN books ON books.book_id = issued_books.book_id "
        "WHERE student_username = ? AND return_date IS NULL ORDER BY due_date",
        (username,)).fetchall()
    connection.close()
    return rows


def get_returned_books(username):
    """Books this student has already returned (with the fine paid)."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT issued_books.*, books.title "
        "FROM issued_books JOIN books ON books.book_id = issued_books.book_id "
        "WHERE student_username = ? AND return_date IS NOT NULL ORDER BY return_date DESC",
        (username,)).fetchall()
    connection.close()
    return rows


def get_all_issued_books():
    """Every issued book with the student's name (borrowed ones first). For the librarian."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT issued_books.*, books.title, users.full_name "
        "FROM issued_books "
        "JOIN books ON books.book_id = issued_books.book_id "
        "JOIN users ON users.username = issued_books.student_username "
        "ORDER BY CASE WHEN return_date IS NOT NULL AND confirmed = 0 THEN 0 "
        "WHEN return_date IS NULL THEN 1 ELSE 2 END, due_date").fetchall()
    connection.close()
    return rows


def find_issue_problem(connection, username, book):
    """Check the issue rules. Returns a message if the book cannot be issued, else None."""
    if book is None:
        return "That book does not exist."

    if book["copies_available"] <= 0:
        return f"Sorry, '{book['title']}' is not available right now."

    held_count = connection.execute(
        "SELECT COUNT(*) FROM issued_books WHERE student_username = ? AND return_date IS NULL",
        (username,)).fetchone()[0]
    if held_count >= MAX_BOOKS:
        return f"You already hold {MAX_BOOKS} books. Return one before borrowing another."

    same_book = connection.execute(
        "SELECT 1 FROM issued_books "
        "WHERE student_username = ? AND book_id = ? AND return_date IS NULL",
        (username, book["book_id"])).fetchone()
    if same_book:
        return f"You are already holding '{book['title']}'."

    return None


def issue_book(username, book_id):
    """Issue a book to a student. Returns (success, message)."""
    connection = get_connection()
    book = connection.execute(
        "SELECT * FROM books WHERE book_id = ? AND removed = 0", (book_id,)).fetchone()

    problem = find_issue_problem(connection, username, book)
    if problem:
        connection.close()
        return False, problem

    issue_date = get_today()
    due_date = issue_date + timedelta(days=LOAN_DAYS)

    connection.execute(
        "INSERT INTO issued_books (student_username, book_id, issue_date, due_date) "
        "VALUES (?, ?, ?, ?)", (username, book_id, str(issue_date), str(due_date)))
    connection.execute(
        "UPDATE books SET copies_available = copies_available - 1 WHERE book_id = ?", (book_id,))
    connection.commit()
    connection.close()
    return True, f"'{book['title']}' issued. Please return it by {due_date}."


def return_book(username, issue_id, return_date_text):
    """Return a borrowed book and work out the fine. Returns (success, message)."""
    # Check the date typed by the student
    try:
        return_date = text_to_date(return_date_text)
    except (ValueError, TypeError):
        return False, "Please enter a valid return date."

    connection = get_connection()
    record = connection.execute(
        "SELECT issued_books.*, books.title "
        "FROM issued_books JOIN books ON books.book_id = issued_books.book_id "
        "WHERE issued_books.id = ? AND issued_books.student_username = ? "
        "AND issued_books.return_date IS NULL", (issue_id, username)).fetchone()

    if record is None:
        connection.close()
        return False, "We could not find that borrowed book."

    if return_date < text_to_date(record["issue_date"]):
        connection.close()
        return False, "The return date cannot be earlier than the issue date."

    fine = calculate_fine(text_to_date(record["due_date"]), return_date)

    # Save the return date and fine. confirmed stays 0 until the librarian confirms.
    connection.execute(
        "UPDATE issued_books SET return_date = ?, fine = ? WHERE id = ?",
        (str(return_date), fine, issue_id))
    connection.commit()
    connection.close()

    if fine == 0:
        return True, f"'{record['title']}' return sent to the librarian for confirmation. No fine."
    return True, f"'{record['title']}' return sent to the librarian for confirmation. Fine: Rs. {fine}."


def add_book(title, author, copies_text):
    """Librarian adds a new book to the catalogue. Returns (success, message)."""
    title = title.strip()
    author = author.strip()
    if not title or not author:
        return False, "Please enter both the title and the author."

    try:
        copies = int(copies_text)
    except ValueError:
        return False, "Copies must be a whole number."
    if copies < 1 or copies > MAX_COPIES:
        return False, f"Copies must be between 1 and {MAX_COPIES}."

    connection = get_connection()
    connection.execute(
        "INSERT INTO books (title, author, copies_available) VALUES (?, ?, ?)",
        (title, author, copies))
    connection.commit()
    connection.close()
    return True, f"'{title}' added with {copies} cop{'y' if copies == 1 else 'ies'}."


def remove_book(book_id):
    """
    Librarian removes a book from the catalogue. Returns (success, message).
    A book cannot be removed while a student still holds it or a return is unconfirmed.
    The record is only hidden (removed = 1), so old borrowing history keeps its title.
    """
    connection = get_connection()
    book = connection.execute(
        "SELECT * FROM books WHERE book_id = ? AND removed = 0", (book_id,)).fetchone()
    if book is None:
        connection.close()
        return False, "That book does not exist."

    copies_out = connection.execute(
        "SELECT COUNT(*) FROM issued_books WHERE book_id = ? AND confirmed = 0",
        (book_id,)).fetchone()[0]
    if copies_out > 0:
        connection.close()
        return False, (f"'{book['title']}' cannot be removed: {copies_out} cop"
                       f"{'y is' if copies_out == 1 else 'ies are'} still with students "
                       "or waiting for return confirmation.")

    connection.execute("UPDATE books SET removed = 1 WHERE book_id = ?", (book_id,))
    connection.commit()
    connection.close()
    return True, f"'{book['title']}' removed from the catalogue."


def count_pending_returns():
    """How many returns are waiting for the librarian to confirm."""
    connection = get_connection()
    count = connection.execute(
        "SELECT COUNT(*) FROM issued_books WHERE return_date IS NOT NULL AND confirmed = 0"
    ).fetchone()[0]
    connection.close()
    return count


def confirm_return(issue_id):
    """Librarian confirms the book is back: mark it confirmed and add the copy back."""
    connection = get_connection()
    record = connection.execute(
        "SELECT issued_books.*, books.title, users.full_name "
        "FROM issued_books "
        "JOIN books ON books.book_id = issued_books.book_id "
        "JOIN users ON users.username = issued_books.student_username "
        "WHERE issued_books.id = ? AND issued_books.return_date IS NOT NULL "
        "AND issued_books.confirmed = 0", (issue_id,)).fetchone()

    if record is None:
        connection.close()
        return False, "No pending return found for that book."

    connection.execute("UPDATE issued_books SET confirmed = 1 WHERE id = ?", (issue_id,))
    connection.execute(
        "UPDATE books SET copies_available = copies_available + 1 WHERE book_id = ?",
        (record["book_id"],))
    connection.commit()
    connection.close()
    return True, f"Return confirmed: '{record['title']}' from {record['full_name']}."


# ======================= Pages: login and logout =======================

@app.route("/")
def home():
    """Send each visitor to the right place."""
    if "username" in session:
        return redirect(home_page_for(session["role"]))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """Show the login form and check the username and password."""
    if "username" in session:
        return redirect(home_page_for(session["role"]))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user, error = check_login(username, password)

        if error:
            flash(error, "error")
            return redirect(url_for("login"))

        session.clear()
        session["username"] = user["username"]
        session["full_name"] = user["full_name"]
        session["role"] = user["role"]
        return redirect(home_page_for(user["role"]))

    return render_template("login.html")


@app.route("/logout")
def logout():
    """End the session."""
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


# ======================= Pages: student area =======================

@app.route("/student/dashboard")
def student_dashboard():
    """Books held (overdue marked), the 3D book shelf and the returned-books history."""
    denied = check_access("student")
    if denied:
        return denied

    username = session["username"]
    held_books = add_status(get_held_books(username))
    returned_books = get_returned_books(username)

    return render_template(
        "student_dashboard.html",
        held_books=held_books,
        returned_books=returned_books,
        all_books=get_all_books(),
        overdue_count=sum(1 for book in held_books if book["overdue"]),
        fines_paid=sum(book["fine"] for book in returned_books),
        today=str(get_today()),
        max_books=MAX_BOOKS,
        loan_days=LOAN_DAYS,
        open_shelf=request.args.get("open") == "1")


@app.route("/student/catalogue")
def student_catalogue():
    """Full catalogue with Issue buttons."""
    denied = check_access("student")
    if denied:
        return denied
    return render_template("catalogue.html", books=get_all_books(), role="student")


@app.route("/student/issue/<int:book_id>", methods=["POST"])
def student_issue(book_id):
    """Issue the chosen book to the logged-in student."""
    denied = check_access("student")
    if denied:
        return denied

    success, message = issue_book(session["username"], book_id)
    flash(message, "success" if success else "error")

    if request.form.get("came_from") == "catalogue":
        return redirect(url_for("student_catalogue"))
    return redirect(url_for("student_dashboard", open=1))   # keep the shelf open


@app.route("/student/return/<int:issue_id>", methods=["POST"])
def student_return(issue_id):
    """Return a book using the date typed by the student."""
    denied = check_access("student")
    if denied:
        return denied

    success, message = return_book(
        session["username"], issue_id, request.form.get("return_date", ""))
    flash(message, "success" if success else "error")
    return redirect(url_for("student_dashboard"))


# ======================= Pages: librarian area =======================

@app.route("/librarian/dashboard")
def librarian_dashboard():
    """All issued books with student name and due date."""
    denied = check_access("librarian")
    if denied:
        return denied

    issued_books = add_status(get_all_issued_books())
    return render_template(
        "librarian_dashboard.html",
        issued_books=issued_books,
        out_count=sum(1 for book in issued_books if book["return_date"] is None),
        overdue_count=sum(1 for book in issued_books if book["overdue"]))


@app.route("/librarian/confirm/<int:issue_id>", methods=["POST"])
def librarian_confirm(issue_id):
    """Librarian confirms that a returned book has been received."""
    denied = check_access("librarian")
    if denied:
        return denied

    success, message = confirm_return(issue_id)
    flash(message, "success" if success else "error")
    return redirect(url_for("librarian_dashboard"))


@app.route("/librarian/books/add", methods=["POST"])
def librarian_add_book():
    """Librarian adds a new book."""
    denied = check_access("librarian")
    if denied:
        return denied

    success, message = add_book(
        request.form.get("title", ""),
        request.form.get("author", ""),
        request.form.get("copies", ""))
    flash(message, "success" if success else "error")
    return redirect(url_for("librarian_catalogue"))


@app.route("/librarian/books/remove/<int:book_id>", methods=["POST"])
def librarian_remove_book(book_id):
    """Librarian removes a book."""
    denied = check_access("librarian")
    if denied:
        return denied

    success, message = remove_book(book_id)
    flash(message, "success" if success else "error")
    return redirect(url_for("librarian_catalogue"))


@app.route("/librarian/catalogue")
def librarian_catalogue():
    """Catalogue for the librarian (view only, no Issue buttons)."""
    denied = check_access("librarian")
    if denied:
        return denied
    return render_template("catalogue.html", books=get_all_books(), role="librarian")


if __name__ == "__main__":
    app.run(debug=True)
