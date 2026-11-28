# Campus Library Desk

A small library web app written fully in Python (Flask + Jinja2 templates + SQLite).
It has **no JavaScript** and needs **no internet** once Flask is installed. The 3D book and the 3D shelf table are pure CSS.

## How to run

1. Install Python 3.8 or newer.
2. Open a terminal inside this folder and run:

```
pip install flask
python app.py
```
(On Windows you can also double-click `run_windows.bat`.)

3. Open **http://127.0.0.1:5000** in your browser.

## Login details

| Role      | Username   | Password |
|-----------|------------|----------|
| Librarian | librarian  | lib123   |
| Student   | student1   | pass1    |
| Student   | student2   | pass2    |
| Student   | student3   | pass3    |

`student1` starts with one **overdue** book (Clean Code) so you can show the overdue mark and the fine straight away.

To reset everything (all records and blocked accounts), run `python database.py`.

## Folder structure

```
library/
  app.py              routes + library rules (due date, fine, limits)
  database.py         tables + sample data
  templates/          HTML pages (Jinja2), no business rules inside
    base.html  login.html  catalogue.html
    student_dashboard.html  librarian_dashboard.html
  static/style.css    all styling and 3D / animation effects
  requirements.txt    Flask
  run_windows.bat     one-click start on Windows
```

## Library rules

- Login: 3 wrong passwords block that account.
- Max 3 books held at once. The same book cannot be held twice at the same time.
- The librarian can add new books (title, author, copies) and remove books from the Catalogue page. A book cannot be removed while a student holds a copy or a return is unconfirmed. Removed books are hidden, so old history still shows their titles.
- Due date = issue date + 7 days.
- Returning a book is a two-step process: the student enters the return date (the fine is worked out then), the librarian sees a notification badge and banner, and presses **Confirm return**. The copy goes back on the shelf only after that confirmation.
- Fine = Rs. 2 per day after the due date, maximum Rs. 50 per book.
- Students and the librarian are kept apart: a student who types a librarian address (or the other way round) is sent back to their own dashboard.

Note: passwords are stored as plain text to keep the project simple. A real system must store hashed passwords.

## How to explain it to your teacher

1. **Login:** `check_login()` compares the password and counts wrong tries in the database. At 3 it blocks the account. A successful login stores the username and role in Flask's `session`.
2. **Separation:** `check_access(role)` runs at the top of every protected page. No session means go to login. Wrong role means go back to your own dashboard.
3. **Issuing:** `issue_book()` checks copies, the 3-book limit and duplicates (`find_issue_problem`), then saves the due date (+7 days using `timedelta`) and reduces the copies.
4. **Returning:** `return_book()` reads the date entered, rejects dates before the issue date, calls `calculate_fine()` and saves the request as "pending". The librarian sees a badge, then `confirm_return()` marks it confirmed and adds the copy back.
5. **Fine:** `calculate_fine()` = late days x 2, capped at 50, and 0 if not late.
6. **Dashboards:** Python prepares the data (`add_status` marks overdue books); the templates only display it. The 3D shelf is a hidden checkbox plus CSS.

## Test checklist

- Wrong password 3 times for `student3` -> account blocked, even with the right password afterwards.
- Log in as `student2`, issue 3 books, then try a 4th -> error.
- Issue the same book twice -> error.
- Book 6 (Database System Concepts) shows "Not available" and has no Issue button.
- Return a book 10 days after its due date -> fine Rs. 20. Return 30 days late -> fine capped at Rs. 50.
- Enter a return date before the issue date -> error.
- Librarian adds a book -> it appears in the student's catalogue. Removing a book that a student holds -> error; removing a free book -> it disappears.
- Student returns a book -> it shows "Waiting for librarian"; log in as the librarian -> red badge on "Issued books" and a banner; press Confirm return -> student sees "Confirmed" and the copies go up by 1.
- As a student open `/librarian/dashboard` -> sent back to the student dashboard. Same the other way.
- Log out, then press the browser Back button -> you cannot see the old page.
