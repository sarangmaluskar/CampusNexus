"""Fee management, payment recording, student fee status, and PDF receipt views."""

from datetime import datetime, timezone
import random
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect, render

from accounts.auth import create_notification
from accounts.decorators import login_required_role
from academics.services import get_student_by_user, get_students_map
from database.mongo import get_collection, serialize_doc, serialize_list, to_object_id
from database.pagination import paginate_collection
from database.validators import safe_regex_query, sanitize_text, validate_float, validate_int
from fees.services import build_fee_receipt_pdf


def _generate_code(prefix: str, collection_name: str, field: str) -> str:
    year = datetime.now().year
    col = get_collection(collection_name)
    while True:
        code = f"{prefix}-{year}-{random.randint(10000, 99999)}"
        if not col.find_one({field: code}):
            return code


def _record_fee_payment(fee_doc: dict, amount: float, method: str, reference: str, recorded_by: str):
    """Record a payment against a fee invoice and update invoice balance/status."""
    now = datetime.now(timezone.utc)
    receipt_no = _generate_code("RCP", "payments", "receipt_number")
    payment_doc = {
        "receipt_number": receipt_no,
        "fee_id": fee_doc["_id"],
        "invoice_number": fee_doc["invoice_number"],
        "student_id": fee_doc["student_id"],
        "student_code": fee_doc.get("student_code", ""),
        "amount": round(amount, 2),
        "payment_method": method,
        "reference_no": reference or f"TXN-{random.randint(100000, 999999)}",
        "recorded_by": recorded_by,
        "paid_at": now,
        "paid_month": now.strftime("%Y-%m"),
    }
    pid = get_collection("payments").insert_one(payment_doc).inserted_id

    new_paid = round(float(fee_doc.get("paid_amount", 0)) + amount, 2)
    total_amt = float(fee_doc.get("amount", 0))
    if new_paid >= total_amt:
        new_paid = total_amt
        new_status = "paid"
    elif new_paid > 0:
        new_status = "partial"
    else:
        new_status = "pending"

    get_collection("fees").update_one(
        {"_id": fee_doc["_id"]},
        {"$set": {"paid_amount": new_paid, "status": new_status, "updated_at": now}},
    )
    return pid, receipt_no


@login_required_role("admin")
def manage_fees_view(request):
    """Admin fee invoice creation, payment recording, and status tracking."""
    fees_col = get_collection("fees")

    if request.method == "POST":
        action = sanitize_text(request.POST.get("action"), 30)
        if action == "create_invoice":
            stu_oid = to_object_id(request.POST.get("student_id"))
            title = sanitize_text(request.POST.get("title"), 150)
            amount = validate_float(request.POST.get("amount", 0), 0.0, 1.0, 1000000.0)
            due_date = sanitize_text(request.POST.get("due_date"), 20)
            stu_doc = get_collection("students").find_one({"_id": stu_oid}) if stu_oid else None
            if not stu_doc or not title or amount <= 0 or not due_date:
                messages.error(request, "Student, title, valid amount, and due date are required.")
            else:
                inv_no = _generate_code("INV", "fees", "invoice_number")
                fees_col.insert_one(
                    {
                        "invoice_number": inv_no,
                        "student_id": stu_doc["_id"],
                        "student_code": stu_doc["student_id"],
                        "title": title,
                        "semester": stu_doc.get("semester", 1),
                        "amount": round(amount, 2),
                        "paid_amount": 0.0,
                        "due_date": due_date,
                        "status": "pending",
                        "created_at": datetime.now(timezone.utc),
                    }
                )
                create_notification(
                    stu_doc["user_id"],
                    f"New Fee Invoice: {inv_no}",
                    f"{title} (₹{amount:,.2f}) is due on {due_date}.",
                    category="fee",
                    link="/fees/my/",
                )
                messages.success(request, f"Invoice {inv_no} created.")
        elif action == "record_payment":
            fee_oid = to_object_id(request.POST.get("fee_id"))
            fee_doc = fees_col.find_one({"_id": fee_oid}) if fee_oid else None
            if not fee_doc:
                messages.error(request, "Fee invoice not found.")
            else:
                remaining = max(0.0, float(fee_doc["amount"]) - float(fee_doc.get("paid_amount", 0)))
                amount = validate_float(request.POST.get("amount", remaining), remaining, 1.0, remaining or 1.0)
                method = sanitize_text(request.POST.get("payment_method", "Bank Transfer"), 40)
                reference = sanitize_text(request.POST.get("reference_no", ""), 80)
                if remaining <= 0:
                    messages.info(request, "This invoice is already fully paid.")
                else:
                    _, receipt_no = _record_fee_payment(
                        fee_doc, amount, method, reference, request.mongo_user.full_name
                    )
                    stu_doc = get_collection("students").find_one({"_id": fee_doc["student_id"]})
                    if stu_doc:
                        create_notification(
                            stu_doc["user_id"],
                            f"Payment Receipt: {receipt_no}",
                            f"Payment of ₹{amount:,.2f} recorded for {fee_doc['invoice_number']}.",
                            category="fee",
                            link="/fees/my/",
                        )
                    messages.success(request, f"Payment recorded! Receipt: {receipt_no}")
        elif action == "delete_invoice":
            fee_oid = to_object_id(request.POST.get("fee_id"))
            if fee_oid:
                fees_col.delete_one({"_id": fee_oid})
                messages.success(request, "Invoice deleted.")
        return redirect("manage_fees")

    q = sanitize_text(request.GET.get("q", ""), 100)
    status_filter = sanitize_text(request.GET.get("status", ""), 20)
    page = validate_int(request.GET.get("page", 1), 1, 1)

    query = {}
    if status_filter in ("pending", "partial", "paid"):
        query["status"] = status_filter
    if q:
        rx = safe_regex_query(q)
        query["$or"] = [{"invoice_number": rx}, {"student_code": rx}, {"title": rx}]

    pagination = paginate_collection(fees_col, query, sort=[("created_at", -1)], page=page, per_page=12)
    stu_map = get_students_map()
    for item in pagination["items"]:
        s = stu_map.get(item.get("student_id", ""))
        item["student_name"] = s["full_name"] if s else "-"
        item["balance"] = round(max(0.0, float(item.get("amount", 0)) - float(item.get("paid_amount", 0))), 2)

    recent_payments = serialize_list(
        list(get_collection("payments").find().sort("paid_at", -1).limit(10))
    )
    for p in recent_payments:
        s = stu_map.get(p.get("student_id", ""))
        p["student_name"] = s["full_name"] if s else "-"

    return render(
        request,
        "fees/manage_fees.html",
        {
            "pagination": pagination,
            "students": list(stu_map.values()),
            "recent_payments": recent_payments,
            "q": q,
            "status_filter": status_filter,
        },
    )


@login_required_role("student")
def student_fees_view(request):
    """Student fee dashboard, simulated payment recording, and downloadable receipts."""
    stu = get_student_by_user(request.mongo_user.object_id)
    if not stu:
        messages.error(request, "Student profile not linked.")
        return redirect("student_dashboard")

    stu_oid = to_object_id(stu["id"])

    if request.method == "POST":
        fee_oid = to_object_id(request.POST.get("fee_id"))
        fee_doc = get_collection("fees").find_one({"_id": fee_oid, "student_id": stu_oid}) if fee_oid else None
        if not fee_doc:
            messages.error(request, "Invoice not found.")
        else:
            remaining = max(0.0, float(fee_doc["amount"]) - float(fee_doc.get("paid_amount", 0)))
            if remaining <= 0:
                messages.info(request, "Invoice already paid.")
            else:
                method = sanitize_text(request.POST.get("payment_method", "CampusPay Online"), 40)
                _, receipt_no = _record_fee_payment(
                    fee_doc, remaining, method, "Self-Service Portal Payment", stu["full_name"]
                )
                messages.success(request, f"Payment recorded! Receipt {receipt_no} generated.")
        return redirect("student_fees")

    invoices = serialize_list(list(get_collection("fees").find({"student_id": stu_oid}).sort("created_at", -1)))
    total_billed = 0.0
    total_paid = 0.0
    for inv in invoices:
        amt = float(inv.get("amount", 0))
        paid = float(inv.get("paid_amount", 0))
        inv["balance"] = round(max(0.0, amt - paid), 2)
        total_billed += amt
        total_paid += paid

    payments = serialize_list(list(get_collection("payments").find({"student_id": stu_oid}).sort("paid_at", -1)))

    return render(
        request,
        "fees/student_fees.html",
        {
            "student": stu,
            "invoices": invoices,
            "payments": payments,
            "total_billed": round(total_billed, 2),
            "total_paid": round(total_paid, 2),
            "total_balance": round(max(0.0, total_billed - total_paid), 2),
        },
    )


@login_required_role("admin", "student")
def download_receipt_pdf_view(request, payment_id):
    """Download a PDF receipt for a payment (students restricted to their own payments)."""
    user = request.mongo_user
    pid = to_object_id(payment_id)
    payment_doc = get_collection("payments").find_one({"_id": pid}) if pid else None
    if not payment_doc:
        messages.error(request, "Payment receipt not found.")
        return redirect("student_fees" if user.role == "student" else "manage_fees")

    if user.role == "student":
        stu = get_student_by_user(user.object_id)
        if not stu or str(payment_doc["student_id"]) != stu["id"]:
            messages.error(request, "Access denied to this receipt.")
            return redirect("student_fees")

    fee_doc = get_collection("fees").find_one({"_id": payment_doc["fee_id"]}) or {}
    stu_doc = get_collection("students").find_one({"_id": payment_doc["student_id"]}) or {}

    pdf_bytes = build_fee_receipt_pdf(
        serialize_doc(payment_doc),
        serialize_doc(fee_doc) or {},
        serialize_doc(stu_doc) or {},
    )
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="Receipt_{payment_doc["receipt_number"]}.pdf"'
    return response
