import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

import psycopg2
import psycopg2.extras
from flask import (Flask, abort, flash, redirect, render_template, request,
                   session, url_for)

from config import DB, SECRET_KEY

app = Flask(__name__)
app.secret_key = SECRET_KEY


# ---------------------------------------------------------------- database
def connect():
    return psycopg2.connect(cursor_factory=psycopg2.extras.RealDictCursor, **DB)


def query(sql, params=None, fetch="all", commit=False):
    """Run one SQL statement. fetch = 'all' | 'one' | None"""
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = (cur.fetchall() if fetch == "all"
                    else cur.fetchone() if fetch == "one" else None)
        if commit:
            conn.commit()
        return rows
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def keep_form():
    """Remember what the user typed so the form is filled in again after an error."""
    if request.method == "POST":
        session["_form"] = {k: v for k, v in request.form.items() if "password" not in k}


@app.errorhandler(psycopg2.Error)
def db_error(e):
    keep_form()
    code = getattr(e, "pgcode", None)
    msg = (e.diag.message_primary if e.diag and e.diag.message_primary else str(e))
    if code == "23505":
        msg = "That value already exists (it must be unique)."
    elif code == "23503":
        msg = "This record is linked to other records, or the linked record does not exist."
    elif code == "23514":
        msg = "A value is not allowed (rule: %s)." % e.diag.constraint_name
    elif code == "23502":
        msg = "%s is required." % e.diag.column_name
    flash(msg, "error")
    return redirect(request.referrer or url_for("dashboard"))


# ---------------------------------------------------------------- helpers
def guard(roles):
    if "user" not in session:
        return redirect(url_for("login"))
    if roles and session["role"] not in roles:
        flash("You do not have access to that page.", "error")
        return redirect(url_for("dashboard"))


def login_required(*roles):
    def deco(f):
        @wraps(f)
        def wrapper(*a, **kw):
            return guard(roles) or f(*a, **kw)
        return wrapper
    return deco


@app.template_filter("fmt")
def fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, Decimal):
        return f"{v:,.2f}"
    if isinstance(v, (date, datetime)):
        return v.strftime("%d %b %Y")
    return v


@app.context_processor
def inject():
    role = session.get("role")
    m = lambda n: url_for("master_list", name=n)
    groups = [
        ("Overview", [
            ("Dashboard", url_for("dashboard"), None, "home", ["/dashboard"]),
            ("Reports", url_for("reports"), None, "chart", ["/reports"]),
        ]),
        ("Sales", [
            ("Orders", url_for("orders"), ("Admin", "Sales", "Warehouse", "Accounts"), "clipboard",
             ["/orders", "/dispatch"]),
            ("New inquiry", url_for("order_new"), ("Admin", "Sales"), "plus", []),
        ]),
        ("Inventory", [
            ("Stock", url_for("stock"), ("Admin", "Warehouse", "Sales"), "box", ["/stock", "/batch"]),
            ("Receive stock", url_for("receive"), ("Admin", "Warehouse"), "inbox", ["/receive"]),
        ]),
        ("Finance", [
            ("Payments", url_for("payments"), ("Admin", "Accounts"), "wallet", ["/payments"]),
        ]),
        ("Master data", [
            ("Customers", m("customers"), MASTERS["customers"]["read"], "users", [m("customers")]),
            ("Suppliers", m("suppliers"), MASTERS["suppliers"]["read"], "truck", [m("suppliers")]),
            ("Materials", m("materials"), MASTERS["materials"]["read"], "flask", [m("materials")]),
            ("Warehouses", m("warehouses"), MASTERS["warehouses"]["read"], "building", [m("warehouses")]),
        ]),
        ("Admin", [
            ("Users", url_for("users"), ("Admin",), "key", ["/users"]),
        ]),
    ]
    path = request.path
    nav_groups = []
    for title, items in groups:
        links = [dict(label=l, url=u, icon=i,
                      active=(path == u) or any(path.startswith(p) for p in pre))
                 for l, u, r, i, pre in items if r is None or role in r]
        for k in links:          # /orders/new belongs to "New inquiry", not "Orders"
            if k["label"] == "Orders" and path == url_for("order_new"):
                k["active"] = False
        if links:
            nav_groups.append(dict(title=title, links=links))
    nav = [(k["label"], k["url"]) for g in nav_groups for k in g["links"]]
    return dict(nav=nav, nav_groups=nav_groups, today=date.today(),
                saved=session.pop("_form", {}))


def num(v):
    v = (v or "").strip()
    if v == "":
        return None
    try:
        return Decimal(v)
    except InvalidOperation:
        raise ValueError("'%s' is not a number" % v)


@app.errorhandler(ValueError)
def value_error(e):
    keep_form()
    flash(str(e), "error")
    return redirect(request.referrer or url_for("dashboard"))


# ---------------------------------------------------------------- login
@app.route("/", methods=["GET", "POST"])
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = query("SELECT username, role FROM app_user "
                  "WHERE username = %s AND password_hash = crypt(%s, password_hash)",
                  (request.form["username"], request.form["password"]), fetch="one")
        if u:
            session["user"], session["role"] = u["username"], u["role"]
            return redirect(url_for("dashboard"))
        flash("Wrong username or password", "error")
    elif "user" in session:
        return redirect(url_for("dashboard"))
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required()
def dashboard():
    return render_template(
        "dashboard.html",
        near=query("SELECT * FROM v_near_expiry"),
        reorder=query("SELECT * FROM v_material_stock WHERE needs_reorder"),
        overdue=query("SELECT * FROM v_overdue"),
        counts=query("SELECT order_status, COUNT(*) AS n FROM sales_order "
                     "GROUP BY order_status ORDER BY order_status"))


# ---------------------------------------------------------------- master data (CRUD)
MASTERS = {
    "customers": dict(
        table="customer", pk="customer_id", title="Customers", order="company_name",
        read=("Admin", "Sales", "Accounts"), write=("Admin",),
        fields=[("company_name", "Company", "text"),
                ("drug_license_no", "Drug licence no", "text"),
                ("contact_person", "Contact person", "text"),
                ("phone", "Phone", "text"), ("email", "Email", "text"),
                ("address", "Address", "text"),
                ("credit_days", "Credit days", "number"),
                ("account_status", "Status", ["Active", "Blocked"]),
                ("customer_type", "Type", ["Repeat", "Occasional"])]),
    "suppliers": dict(
        table="supplier", pk="supplier_id", title="Suppliers", order="supplier_name",
        read=("Admin", "Warehouse"), write=("Admin",),
        fields=[("supplier_name", "Name", "text"),
                ("supplier_type", "Type", ["Local", "Foreign"]),
                ("contact_person", "Contact person", "text"),
                ("phone", "Phone", "text"), ("email", "Email", "text"),
                ("country", "Country", "text"), ("address", "Address", "text")]),
    "materials": dict(
        table="material", pk="material_id", title="Materials", order="material_name",
        read=("Admin", "Warehouse", "Sales"), write=("Admin",),
        fields=[("material_name", "Name", "text"), ("category", "Category", "text"),
                ("unit_of_measure", "Unit", "text"),
                ("storage_type", "Storage", ["Ambient", "Cold"]),
                ("is_controlled", "Controlled", "bool"),
                ("reorder_level", "Reorder level", "number")]),
    "warehouses": dict(
        table="warehouse", pk="warehouse_id", title="Warehouses", order="warehouse_name",
        read=("Admin", "Warehouse"), write=("Admin",),
        fields=[("warehouse_name", "Name", "text"), ("address", "Address", "text"),
                ("has_cold_storage", "Cold storage", "bool"),
                ("handles_controlled", "Controlled substances", "bool")]),
}


def master_cfg(name):
    return MASTERS.get(name) or abort(404)


@app.route("/m/<name>")
def master_list(name):
    cfg = master_cfg(name)
    if (r := guard(cfg["read"])):
        return r
    rows = query(f"SELECT * FROM {cfg['table']} ORDER BY {cfg['order']}")          # READ
    edit_id = request.args.get("edit", type=int)
    edit = next((r for r in rows if r[cfg["pk"]] == edit_id), None)
    return render_template("master.html", name=name, cfg=cfg, rows=rows, edit=edit)


@app.route("/m/<name>/save", methods=["POST"])
def master_save(name):
    cfg = master_cfg(name)
    if (r := guard(cfg["write"])):
        return r
    vals = []
    for col, _, kind in cfg["fields"]:
        raw = request.form.get(col, "")
        vals.append((col in request.form) if kind == "bool"
                    else num(raw) if kind == "number" else (raw.strip() or None))
    cols = [f[0] for f in cfg["fields"]]
    rid = request.form.get("id")
    if rid:                                                                        # UPDATE
        sets = ", ".join(f"{c} = %s" for c in cols)
        query(f"UPDATE {cfg['table']} SET {sets} WHERE {cfg['pk']} = %s",
              vals + [int(rid)], fetch=None, commit=True)
    else:                                                                          # CREATE
        marks = ", ".join(["%s"] * len(cols))
        query(f"INSERT INTO {cfg['table']} ({', '.join(cols)}) VALUES ({marks})",
              vals, fetch=None, commit=True)
    flash("Saved.")
    return redirect(url_for("master_list", name=name))


@app.route("/m/<name>/<int:rid>/delete", methods=["POST"])
def master_delete(name, rid):
    cfg = master_cfg(name)
    if (r := guard(cfg["write"])):
        return r
    query(f"DELETE FROM {cfg['table']} WHERE {cfg['pk']} = %s", (rid,),            # DELETE
          fetch=None, commit=True)
    flash("Deleted.")
    return redirect(url_for("master_list", name=name))


# ---------------------------------------------------------------- stock
@app.route("/stock")
@login_required("Admin", "Warehouse", "Sales")
def stock():
    q = request.args.get("q", "").strip()
    show = request.args.get("show", "available")
    sql = ("SELECT *, CASE WHEN expiry_date < CURRENT_DATE THEN 'Expired' "
           "WHEN quality_status = 'Quarantined' THEN 'Quarantined' ELSE 'OK' END AS state "
           "FROM v_batch_stock WHERE (material_name ILIKE %s OR batch_number ILIKE %s)")
    if show != "all":
        sql += " AND quantity_available > 0"
    sql += " ORDER BY material_name, received_date, batch_id"
    rows = query(sql, ("%" + q + "%", "%" + q + "%"))
    return render_template("stock.html", rows=rows, q=q, show=show)


@app.route("/receive", methods=["GET", "POST"])
@login_required("Admin", "Warehouse")
def receive():
    if request.method == "POST":
        f = request.form
        row = query("SELECT fn_receive_batch(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) AS id",
                    (f["material_id"], f["supplier_id"], f["warehouse_id"],
                     f["batch_number"].strip(), f["manufacturer"].strip(),
                     f["mfg"], f["expiry"], num(f["qty"]), num(f["cost"]),
                     f["coa"].strip() or None, f["received"]),
                    fetch="one", commit=True)
        flash("Batch received (batch id %s)." % row["id"])
        return redirect(url_for("batch_view", bid=row["id"]))
    return render_template(
        "receive.html",
        materials=query("SELECT material_id, material_name, storage_type, is_controlled "
                        "FROM material ORDER BY material_name"),
        suppliers=query("SELECT supplier_id, supplier_name FROM supplier ORDER BY supplier_name"),
        warehouses=query("SELECT warehouse_id, warehouse_name, has_cold_storage, handles_controlled "
                         "FROM warehouse ORDER BY warehouse_name"))


@app.route("/batch/<int:bid>")
@login_required("Admin", "Warehouse", "Sales")
def batch_view(bid):
    b = query("SELECT * FROM v_batch_stock WHERE batch_id = %s", (bid,), fetch="one") or abort(404)
    detail = query("SELECT coa_reference, landing_cost_per_unit, manufacturing_date "
                   "FROM batch WHERE batch_id = %s", (bid,), fetch="one")
    cust = query("SELECT * FROM fn_batch_customers(%s)", (bid,))
    remarks = {r["order_id"]: r["remarks"] for r in query(
        "SELECT order_id, remarks FROM sales_order WHERE order_id = ANY(%s)",
        ([c["order_id"] for c in cust],))}
    warehouses = query("SELECT warehouse_id, warehouse_name, has_cold_storage, handles_controlled "
                       "FROM warehouse ORDER BY warehouse_name")
    return render_template("batch.html", b=b, d=detail, cust=cust, remarks=remarks,
                           warehouses=warehouses)


@app.route("/batch/<int:bid>/move", methods=["POST"])
@login_required("Admin", "Warehouse")
def batch_move(bid):
    query("CALL sp_move_batch(%s, %s)", (bid, request.form["warehouse_id"]),
          fetch=None, commit=True)
    flash("Batch moved to the new warehouse.")
    return redirect(url_for("batch_view", bid=bid))


@app.route("/batch/<int:bid>/outcome", methods=["POST"])
@login_required("Admin", "Warehouse")
def batch_outcome(bid):
    f = request.form
    query("CALL sp_record_complaint_outcome(%s, %s, %s, %s)",
          (f["order_id"], bid, f["outcome"], f.get("note") or None), fetch=None, commit=True)
    flash("Outcome saved in the order's remarks.")
    return redirect(url_for("batch_view", bid=bid))


@app.route("/batch/<int:bid>/quality", methods=["POST"])
@login_required("Admin", "Warehouse")
def batch_quality(bid):
    if request.form["action"] == "quarantine":
        query("CALL sp_quarantine_batch(%s)", (bid,), fetch=None, commit=True)
        flash("Batch quarantined. The customers who received it are listed below.")
    elif session["role"] == "Admin":
        query("UPDATE batch SET quality_status = 'Approved' WHERE batch_id = %s",
              (bid,), fetch=None, commit=True)
        flash("Batch released.")
    return redirect(url_for("batch_view", bid=bid))


# ---------------------------------------------------------------- orders
@app.route("/orders")
@login_required("Admin", "Sales", "Warehouse", "Accounts")
def orders():
    status = request.args.get("status", "")
    sql = ("SELECT so.order_id, c.company_name, so.inquiry_date, so.inquiry_channel, "
           "so.order_status, (SELECT COUNT(*) FROM order_item oi WHERE oi.order_id = so.order_id) AS items "
           "FROM sales_order so JOIN customer c ON c.customer_id = so.customer_id ")
    params = ()
    if status:
        sql += "WHERE so.order_status = %s "
        params = (status,)
    rows = query(sql + "ORDER BY so.order_id DESC", params)
    counts = {r["order_status"]: r["n"] for r in query(
        "SELECT order_status, COUNT(*) AS n FROM sales_order GROUP BY order_status")}
    return render_template("orders.html", rows=rows, status=status, counts=counts)


@app.route("/orders/new", methods=["GET", "POST"])
@login_required("Admin", "Sales")
def order_new():
    if request.method == "POST":
        f = request.form
        items = []
        for i in range(6):
            if f.get(f"m{i}") and f.get(f"q{i}"):
                items.append((int(f[f"m{i}"]), num(f[f"q{i}"]), num(f.get(f"p{i}")) or Decimal(0),
                              f.get(f"e{i}") or None))
        if not items:
            keep_form()
            flash("Add at least one material to the order.", "error")
            return redirect(url_for("order_new"))
        if len({i[0] for i in items}) < len(items):
            keep_form()
            flash("A material can appear only once per order.", "error")
            return redirect(url_for("order_new"))
        conn = connect()
        try:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO sales_order (customer_id, inquiry_channel, remarks) "
                            "VALUES (%s,%s,%s) RETURNING order_id",
                            (f["customer_id"], f["channel"], f.get("remarks") or None))
                oid = cur.fetchone()["order_id"]
                for m, q, p, e in items:
                    cur.execute("INSERT INTO order_item (order_id, material_id, quantity_requested, "
                                "quoted_unit_price, min_expiry_required) VALUES (%s,%s,%s,%s,%s)",
                                (oid, m, q, p, e))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        flash("Inquiry recorded.")
        return redirect(url_for("order_view", oid=oid))
    return render_template(
        "order_new.html",
        customers=query("SELECT customer_id, company_name, account_status FROM customer ORDER BY company_name"),
        materials=query("SELECT material_id, material_name, unit_of_measure FROM material ORDER BY material_name"))


def order_items(oid):
    return query(
        "SELECT oi.*, m.material_name, m.unit_of_measure, "
        " COALESCE((SELECT SUM(di.quantity_dispatched) FROM dispatch_item di "
        "   JOIN dispatch d ON d.dispatch_id = di.dispatch_id "
        "   JOIN batch b ON b.batch_id = di.batch_id "
        "   WHERE d.order_id = oi.order_id AND b.material_id = oi.material_id), 0) AS dispatched "
        "FROM order_item oi JOIN material m ON m.material_id = oi.material_id "
        "WHERE oi.order_id = %s ORDER BY m.material_name", (oid,))


@app.route("/orders/<int:oid>")
@login_required("Admin", "Sales", "Warehouse", "Accounts")
def order_view(oid):
    o = query("SELECT so.*, c.company_name, c.credit_days FROM sales_order so "
              "JOIN customer c ON c.customer_id = so.customer_id WHERE so.order_id = %s",
              (oid,), fetch="one") or abort(404)
    editable = (o["order_status"] in ("Inquiry", "Quoted")
                and session["role"] in ("Admin", "Sales"))
    free = query("SELECT material_id, material_name, unit_of_measure FROM material "
                 "WHERE material_id NOT IN (SELECT material_id FROM order_item WHERE order_id = %s) "
                 "ORDER BY material_name", (oid,)) if editable else []
    return render_template("order_view.html", o=o, items=order_items(oid), editable=editable,
                           free=free,
                           invoices=query("SELECT * FROM v_invoice_summary WHERE order_id = %s "
                                          "ORDER BY dispatch_id", (oid,)))


def require_editable(oid):
    o = query("SELECT order_status FROM sales_order WHERE order_id = %s", (oid,), fetch="one") or abort(404)
    if o["order_status"] not in ("Inquiry", "Quoted"):
        raise ValueError("Items can only be changed while the order is an Inquiry or Quoted.")


@app.route("/orders/<int:oid>/items/save", methods=["POST"])
@login_required("Admin", "Sales")
def order_item_save(oid):
    require_editable(oid)
    f = request.form
    query("INSERT INTO order_item (order_id, material_id, quantity_requested, quoted_unit_price, "
          "min_expiry_required) VALUES (%s,%s,%s,%s,%s) "
          "ON CONFLICT (order_id, material_id) DO UPDATE SET "
          "quantity_requested = EXCLUDED.quantity_requested, "
          "quoted_unit_price = EXCLUDED.quoted_unit_price, "
          "min_expiry_required = EXCLUDED.min_expiry_required",
          (oid, f["material_id"], num(f.get("qty")), num(f.get("price")) or Decimal(0),
           f.get("min_expiry") or None), fetch=None, commit=True)
    flash("Order line saved.")
    return redirect(url_for("order_view", oid=oid))


@app.route("/orders/<int:oid>/items/<int:mid>/delete", methods=["POST"])
@login_required("Admin", "Sales")
def order_item_delete(oid, mid):
    require_editable(oid)
    n = query("SELECT COUNT(*) AS n FROM order_item WHERE order_id = %s", (oid,), fetch="one")["n"]
    if n <= 1:
        raise ValueError("An order must keep at least one item.")
    query("DELETE FROM order_item WHERE order_id = %s AND material_id = %s", (oid, mid),
          fetch=None, commit=True)
    flash("Order line removed.")
    return redirect(url_for("order_view", oid=oid))


@app.route("/orders/<int:oid>/<action>", methods=["POST"])
@login_required("Admin", "Sales")
def order_action(oid, action):
    sql = {
        "quote": "UPDATE sales_order SET order_status='Quoted', quotation_date=CURRENT_DATE "
                 "WHERE order_id=%s AND order_status='Inquiry'",
        "accept": "UPDATE sales_order SET order_status='Accepted', accepted_date=CURRENT_DATE "
                  "WHERE order_id=%s AND order_status='Quoted'",
        "cancel": "UPDATE sales_order SET order_status='Cancelled' "
                  "WHERE order_id=%s AND order_status IN ('Inquiry','Quoted','Accepted')",
    }.get(action) or abort(404)
    query(sql, (oid,), fetch=None, commit=True)
    return redirect(url_for("order_view", oid=oid))


# ---------------------------------------------------------------- dispatch
@app.route("/orders/<int:oid>/dispatch", methods=["GET", "POST"])
@login_required("Admin", "Warehouse")
def dispatch_new(oid):
    o = query("SELECT so.*, c.company_name FROM sales_order so JOIN customer c "
              "ON c.customer_id = so.customer_id WHERE so.order_id = %s", (oid,), fetch="one") or abort(404)
    if o["order_status"] not in ("Accepted", "Partially Delivered"):
        flash("Only Accepted or Partially Delivered orders can be dispatched.", "error")
        return redirect(url_for("order_view", oid=oid))
    if request.method == "POST":
        lines = []
        for k, v in request.form.items():
            if k.startswith("qty_") and (num(v) or 0) > 0:
                lines.append({"batch_id": int(k[4:]), "qty": str(num(v))})
        if not lines:
            keep_form()
            flash("Enter a quantity for at least one batch.", "error")
            return redirect(url_for("dispatch_new", oid=oid))
        row = query("SELECT fn_create_dispatch(%s, %s::jsonb, %s::date) AS id",
                    (oid, json.dumps(lines), request.form["dispatch_date"]),
                    fetch="one", commit=True)
        flash("Dispatch created with challan and invoice.")
        return redirect(url_for("dispatch_view", did=row["id"]))
    plan = []
    for it in order_items(oid):
        remaining = it["quantity_requested"] - it["dispatched"]
        if remaining <= 0:
            continue
        sug = query("SELECT * FROM fn_suggest_fifo(%s, %s, %s)",
                    (it["material_id"], remaining, it["min_expiry_required"]))
        suggested = {s["batch_id"]: s["suggested_qty"] for s in sug}
        total = sum(suggested.values(), Decimal(0))
        usable = query("SELECT * FROM v_batch_stock WHERE material_id = %s "
                       "AND quality_status = 'Approved' AND expiry_date >= CURRENT_DATE "
                       "AND quantity_available > 0 ORDER BY received_date, batch_id",
                       (it["material_id"],))
        rows = [dict(b, suggested=suggested.get(b["batch_id"])) for b in usable]
        plan.append(dict(item=it, remaining=remaining, rows=rows, short=remaining - total))
    return render_template("dispatch_new.html", o=o, plan=plan)


@app.route("/dispatch/<int:did>")
@login_required("Admin", "Warehouse", "Accounts", "Sales")
def dispatch_view(did):
    inv = query("SELECT s.*, d.dispatch_date, c.address, c.drug_license_no FROM v_invoice_summary s "
                "JOIN dispatch d ON d.dispatch_id = s.dispatch_id "
                "JOIN customer c ON c.customer_id = s.customer_id WHERE s.dispatch_id = %s",
                (did,), fetch="one") or abort(404)
    lines = query(
        "SELECT m.material_name, m.unit_of_measure, b.batch_number, b.manufacturer_name, "
        " b.expiry_date, b.coa_reference, di.quantity_dispatched, oi.quoted_unit_price, "
        " di.quantity_dispatched * oi.quoted_unit_price AS line_total "
        "FROM dispatch_item di JOIN dispatch d ON d.dispatch_id = di.dispatch_id "
        "JOIN batch b ON b.batch_id = di.batch_id JOIN material m ON m.material_id = b.material_id "
        "JOIN order_item oi ON oi.order_id = d.order_id AND oi.material_id = b.material_id "
        "WHERE di.dispatch_id = %s ORDER BY m.material_name", (did,))
    return render_template("dispatch_view.html", inv=inv, lines=lines)


# ---------------------------------------------------------------- payments
@app.route("/payments")
@login_required("Admin", "Accounts")
def payments():
    show = request.args.get("show", "due")
    sql = "SELECT * FROM v_invoice_summary "
    if show == "due":
        sql += "WHERE balance > 0 "
    rows = query(sql + "ORDER BY due_date, dispatch_id")
    return render_template("payments.html", rows=rows, show=show)


@app.route("/payments/<int:did>", methods=["GET", "POST"])
@login_required("Admin", "Accounts")
def payment_view(did):
    if request.method == "POST":
        f = request.form
        query("CALL sp_record_payment(%s, %s, %s::date, %s)",
              (did, num(f["amount"]), f["date"], f.get("remarks") or None),
              fetch=None, commit=True)
        flash("Payment recorded.")
        return redirect(url_for("payment_view", did=did))
    inv = query("SELECT * FROM v_invoice_summary WHERE dispatch_id = %s", (did,), fetch="one") or abort(404)
    pays = query("SELECT * FROM payment WHERE dispatch_id = %s ORDER BY payment_date, payment_id", (did,))
    return render_template("payment_view.html", inv=inv, pays=pays)


@app.route("/payments/<int:did>/<int:pid>/edit", methods=["POST"])
@login_required("Admin", "Accounts")
def payment_edit(did, pid):
    f = request.form
    query("CALL sp_update_payment(%s, %s, %s::date, %s)",
          (pid, num(f["amount"]), f["date"], f.get("remarks") or None), fetch=None, commit=True)
    flash("Payment updated.")
    return redirect(url_for("payment_view", did=did))


@app.route("/payments/<int:did>/<int:pid>/delete", methods=["POST"])
@login_required("Admin", "Accounts")
def payment_delete(did, pid):
    query("DELETE FROM payment WHERE payment_id = %s AND dispatch_id = %s", (pid, did),
          fetch=None, commit=True)
    flash("Payment deleted.")
    return redirect(url_for("payment_view", did=did))


# ---------------------------------------------------------------- users (Admin)
def is_last_admin(uid):
    row = query("SELECT role FROM app_user WHERE user_id = %s", (uid,), fetch="one")
    n = query("SELECT COUNT(*) AS n FROM app_user WHERE role = 'Admin'", fetch="one")["n"]
    return bool(row and row["role"] == "Admin" and n <= 1)


@app.route("/users")
@login_required("Admin")
def users():
    rows = query("SELECT user_id, username, full_name, role FROM app_user ORDER BY username")
    edit_id = request.args.get("edit", type=int)
    edit = next((r for r in rows if r["user_id"] == edit_id), None)
    return render_template("users.html", rows=rows, edit=edit)


@app.route("/users/save", methods=["POST"])
@login_required("Admin")
def user_save():
    f = request.form
    uid = f.get("id")
    if uid:                                                                       # UPDATE
        if f["role"] != "Admin" and is_last_admin(int(uid)):
            raise ValueError("There must be at least one Admin.")
        query("UPDATE app_user SET full_name = %s, role = %s WHERE user_id = %s",
              (f.get("full_name") or None, f["role"], int(uid)), fetch=None, commit=True)
    else:                                                                         # CREATE
        if len(f.get("password", "")) < 6:
            raise ValueError("The password must be at least 6 characters.")
        query("INSERT INTO app_user (username, password_hash, full_name, role) "
              "VALUES (%s, crypt(%s, gen_salt('bf')), %s, %s)",
              (f["username"].strip(), f["password"], f.get("full_name") or None, f["role"]),
              fetch=None, commit=True)
    flash("Saved.")
    return redirect(url_for("users"))


@app.route("/users/<int:uid>/password", methods=["POST"])
@login_required("Admin")
def user_password(uid):
    pw = request.form.get("new_password", "")
    if len(pw) < 6:
        raise ValueError("The password must be at least 6 characters.")
    query("UPDATE app_user SET password_hash = crypt(%s, gen_salt('bf')) WHERE user_id = %s",
          (pw, uid), fetch=None, commit=True)
    flash("Password changed.")
    return redirect(url_for("users"))


@app.route("/users/<int:uid>/delete", methods=["POST"])
@login_required("Admin")
def user_delete(uid):
    row = query("SELECT username FROM app_user WHERE user_id = %s", (uid,), fetch="one") or abort(404)
    if row["username"] == session["user"]:
        raise ValueError("You cannot delete the account you are logged in with.")
    if is_last_admin(uid):
        raise ValueError("There must be at least one Admin.")
    query("DELETE FROM app_user WHERE user_id = %s", (uid,), fetch=None, commit=True)  # DELETE
    flash("User deleted.")
    return redirect(url_for("users"))


# ---------------------------------------------------------------- reports
@app.route("/reports")
@login_required()
def reports():
    return render_template(
        "reports.html",
        stock=query("SELECT * FROM v_material_stock ORDER BY material_name"),
        near=query("SELECT * FROM v_near_expiry"),
        batches=query("SELECT * FROM v_batch_stock ORDER BY material_name, received_date"),
        outstanding=query("SELECT customer_id, company_name, COUNT(*) AS invoices, "
                          "SUM(balance) AS outstanding FROM v_invoice_summary WHERE balance > 0 "
                          "GROUP BY customer_id, company_name ORDER BY outstanding DESC"),
        overdue=query("SELECT * FROM v_overdue"),
        suppliers=query("SELECT * FROM v_top_suppliers"),
        threshold=query("SELECT setting_value FROM app_setting WHERE setting_key = 'near_expiry_days'",
                        fetch="one")["setting_value"])


@app.route("/settings/near-expiry", methods=["POST"])
@login_required("Admin")
def set_near_expiry():
    days = int(request.form["days"])
    if days < 0:
        raise ValueError("Days must be 0 or more")
    query("UPDATE app_setting SET setting_value = %s WHERE setting_key = 'near_expiry_days'",
          (str(days),), fetch=None, commit=True)
    flash("Near-expiry threshold updated.")
    return redirect(url_for("reports"))


if __name__ == "__main__":
    app.run(debug=True)