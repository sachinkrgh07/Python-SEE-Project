"""
database.py - creates the SQLite database and fills it with sample data.

Run "python database.py" on its own to RESET the database
(this also un-blocks any locked account).
"""
import os
import sqlite3
from datetime import date, timedelta

# The database file lives next to this script
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "library.db")


def get_connection():
    """Open a connection to the database. Rows can be read like dictionaries."""
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def create_tables(connection):
    """Create the three tables if they do not exist yet."""
    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL,              -- 'student' or 'librarian'
            failed_attempts INTEGER NOT NULL DEFAULT 0
        )""")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS books (
            book_id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            copies_available INTEGER NOT NULL,
            removed INTEGER NOT NULL DEFAULT 0   -- 1 = librarian removed it from the catalogue
        )""")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS issued_books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_username TEXT NOT NULL,
            book_id INTEGER NOT NULL,
            issue_date TEXT NOT NULL,        -- stored as YYYY-MM-DD
            due_date TEXT NOT NULL,
            return_date TEXT,                -- empty (NULL) until the book is returned
            fine INTEGER NOT NULL DEFAULT 0,
            confirmed INTEGER NOT NULL DEFAULT 0   -- 1 once the librarian confirms the return
        )""")

    # Upgrade an older database that was created before the "removed" column existed
    book_columns = [row["name"] for row in connection.execute("PRAGMA table_info(books)")]
    if "removed" not in book_columns:
        connection.execute("ALTER TABLE books ADD COLUMN removed INTEGER NOT NULL DEFAULT 0")

    # Upgrade an older database that was created before the "confirmed" column existed
    columns = [row["name"] for row in connection.execute("PRAGMA table_info(issued_books)")]
    if "confirmed" not in columns:
        connection.execute("ALTER TABLE issued_books ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0")
        connection.execute("UPDATE issued_books SET confirmed = 1 WHERE return_date IS NOT NULL")


def add_sample_data(connection):
    """Insert sample users, books and one overdue book (only when the tables are empty)."""
    already_filled = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if already_filled > 0:
        return

    users = [
        ("librarian", "lib123", "Mrs. Meera Rao", "librarian"),
        ("student1", "pass1", "Aarav Sharma", "student"),
        ("student2", "pass2", "Diya Patel", "student"),
        ("student3", "pass3", "Rohan Iyer", "student"),
    ]
    for username, password, full_name, role in users:
        connection.execute(
            "INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)",
            (username, password, full_name, role))

    books = [
        (1, "Python Crash Course", "Eric Matthes", 3),
        (2, "Clean Code", "Robert C. Martin", 2),
        (3, "Introduction to Algorithms", "Thomas H. Cormen", 1),
        (4, "Wings of Fire", "A. P. J. Abdul Kalam", 4),
        (5, "The Pragmatic Programmer", "Andrew Hunt", 2),
        (6, "Database System Concepts", "Abraham Silberschatz", 0),   # not available
        (7, "Discrete Mathematics", "Kenneth H. Rosen", 3),
        (8, "Operating System Concepts", "Peter B. Galvin", 2),
    ]
    connection.executemany(
        "INSERT INTO books (book_id, title, author, copies_available) VALUES (?, ?, ?, ?)", books)

    # Demo record: student1 borrowed "Clean Code" 12 days ago, so it is already overdue
    issue_date = date.today() - timedelta(days=12)
    due_date = issue_date + timedelta(days=7)
    connection.execute(
        "INSERT INTO issued_books (student_username, book_id, issue_date, due_date) "
        "VALUES (?, ?, ?, ?)", ("student1", 2, str(issue_date), str(due_date)))
    connection.execute("UPDATE books SET copies_available = copies_available - 1 WHERE book_id = 2")


def setup_database():
    """Create the tables and sample data. Safe to call every time the app starts."""
    connection = get_connection()
    create_tables(connection)
    add_sample_data(connection)
    connection.commit()
    connection.close()


if __name__ == "__main__":
    # Reset: delete the old file and build a fresh database
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    setup_database()
    print("Database reset. Sample data added.")
