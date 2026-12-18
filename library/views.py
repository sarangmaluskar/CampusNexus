"""Library management views for Admin, Faculty, and Students."""

from datetime import date, datetime, timedelta, timezone
from django.contrib import messages
from django.shortcuts import redirect, render
from pymongo.errors import DuplicateKeyError

from accounts.auth import create_notification
from accounts.decorators import login_required_role
from database.mongo import get_collection, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import safe_regex_query, sanitize_text, validate_int


@login_required_role("admin")
def manage_library_view(request):
    """Admin library book CRUD, issuing, returning, and overdue fine tracking."""
    books_col = get_collection("books")
    tx_col = get_collection("library_transactions")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action"), 30)
        if action == "add_book":
            title = sanitize_text(request.POST.get("title"), 160)
            author = sanitize_text(request.POST.get("author"), 120)
            isbn = sanitize_text(request.POST.get("isbn"), 40).upper()
            category = sanitize_text(request.POST.get("category", "Computer Science"), 60)
            total_copies = validate_int(request.POST.get("total_copies", 5), 5, 1, 500)
            shelf = sanitize_text(request.POST.get("shelf_location", "A-101"), 30)
            if not title or not author or not isbn:
                messages.error(request, "Book title, author, and ISBN are required.")
            else:
                try:
                    books_col.insert_one(
                        {
                            "title": title,
                            "author": author,
                            "isbn": isbn,
                            "category": category,
                            "total_copies": total_copies,
                            "available_copies": total_copies,
                            "shelf_location": shelf,
                            "created_at": datetime.now(timezone.utc),
                        }
                    )
                    messages.success(request, f"Book '{title}' added to catalog.")
                except DuplicateKeyError:
                    messages.error(request, "A book with this ISBN already exists.")
        elif action == "delete_book":
            bid = to_object_id(request.POST.get("book_id"))
            if bid:
                books_col.delete_one({"_id": bid})
                messages.success(request, "Book deleted from catalog.")
        elif action == "issue_book":
            bid = to_object_id(request.POST.get("book_id"))
            uid = to_object_id(request.POST.get("user_id"))
            days = validate_int(request.POST.get("due_days", 14), 14, 1, 60)
            book = books_col.find_one({"_id": bid}) if bid else None
            borrower = get_collection("users").find_one({"_id": uid}) if uid else None
            if not book or not borrower:
                messages.error(request, "Select a valid book and borrower.")
            elif int(book.get("available_copies", 0)) < 1:
                messages.error(request, "No available copies of this book right now.")
            else:
                issue_date = date.today().isoformat()
                due_date = (date.today() + timedelta(days=days)).isoformat()
                tx_col.insert_one(
                    {
                        "book_id": book["_id"],
                        "book_title": book["title"],
                        "isbn": book["isbn"],
                        "user_id": borrower["_id"],
                        "borrower_name": borrower.get("full_name", borrower["username"]),
                        "borrower_role": borrower.get("role", "student"),
                        "issue_date": issue_date,
                        "due_date": due_date,
                        "return_date": "",
                        "fine_amount": 0,
                        "status": "issued",
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                books_col.update_one({"_id": book["_id"]}, {"$inc": {"available_copies": -1}})
                create_notification(
                    borrower["_id"],
                    f"Library Book Issued: {book['title']}",
                    f"Due date is {due_date}. Please return on time to avoid overdue fines.",
                    category="library",
                    link="/library/my/",
                )
                messages.success(request, f"Issued '{book['title']}' to {borrower['full_name']}.")
        elif action == "return_book":
            tx_id = to_object_id(request.POST.get("transaction_id"))
            tx = tx_col.find_one({"_id": tx_id}) if tx_id else None
            if tx and tx.get("status") == "issued":
                today_str = date.today().isoformat()
                fine = 0
                try:
                    due_dt = date.fromisoformat(tx["due_date"])
                    overdue_days = (date.today() - due_dt).days
                    if overdue_days > 0:
                        fine = overdue_days * 10
                except Exception:
                    fine = 0

                tx_col.update_one(
                    {"_id": tx_id},
                    {
                        "$set": {
                            "status": "returned",
                            "return_date": today_str,
                            "fine_amount": fine,
                            "updated_at": datetime.now(timezone.utc),
                        }
                    },
                )
                books_col.update_one({"_id": tx["book_id"]}, {"$inc": {"available_copies": 1}})
                messages.success(
                    request,
                    f"Book returned. Overdue fine: ₹{fine}." if fine else "Book returned on time.",
                )
        return redirect("manage_library")

    q = sanitize_text(request.GET.get("q", ""), 100)
    page = validate_int(request.GET.get("page", 1), 1, 1)
    query = {}
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"title": rx}, {"author": rx}, {"isbn": rx}, {"category": rx}]

    pagination = paginate_collection(books_col, query, sort=[("title", 1)], page=page, per_page=10)
    active_txs = serialize_list(
        list(tx_col.find().sort([("status", 1), ("due_date", 1)]).limit(25))
    )
    today_iso = date.today().isoformat()
    for t in active_txs:
        t["is_overdue"] = t.get("status") == "issued" and (t.get("due_date", "9999-99-99") < today_iso)

    borrowers = serialize_list(
        list(get_collection("users").find({"role": {"$in": ["student", "faculty"]}, "is_active": True}).sort("full_name", 1))
    )
    all_books = serialize_list(list(books_col.find({"available_copies": {"$gt": 0}}).sort("title", 1)))

    return render(
        request,
        "library/manage_library.html",
        {
            "pagination": pagination,
            "transactions": active_txs,
            "borrowers": borrowers,
            "available_books": all_books,
            "q": q,
        },
    )


@login_required_role("student", "faculty")
def my_library_view(request):
    """Student/Faculty view of borrowed library records, overdue alerts, and catalog."""
    user = request.mongo_user
    txs = serialize_list(
        list(get_collection("library_transactions").find({"user_id": user.object_id}).sort("created_at", -1))
    )
    today_iso = date.today().isoformat()
    overdue_count = 0
    for t in txs:
        is_overdue = t.get("status") == "issued" and (t.get("due_date", "9999-99-99") < today_iso)
        t["is_overdue"] = is_overdue
        if is_overdue:
            overdue_count += 1

    q = sanitize_text(request.GET.get("q", ""), 100)
    page = validate_int(request.GET.get("page", 1), 1, 1)
    query = {}
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"title": rx}, {"author": rx}, {"category": rx}, {"isbn": rx}]
    catalog = paginate_collection(get_collection("books"), query, sort=[("title", 1)], page=page, per_page=10)

    return render(
        request,
        "library/my_library.html",
        {
            "transactions": txs,
            "overdue_count": overdue_count,
            "catalog": catalog,
            "q": q,
        },
    )
