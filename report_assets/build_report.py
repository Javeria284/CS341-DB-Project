"""Builds the final (Milestone 2) report from the Milestone 1 report plus new sections.

Run from the project folder:  python report_assets/build_report.py
Output: DB_PROJECT_Final_Report_M2.docx
"""
import copy
import os
import re

import docx
import psycopg2
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = os.path.join(ROOT, "report_assets")
SC = os.path.join(A, "screens")      # app screenshots, first round (full desktop, no overlay)
SC2 = os.path.join(A, "screens2")    # app screenshots of the new features (window captures)
TL = os.path.join(A, "tools2")       # pgAdmin and Visual Studio window captures
DG = os.path.join(A, "diagrams")
SRC = os.path.join(ROOT, "DB_PROJECT_M1_final_.docx")
OUT = os.path.join(ROOT, "DB_PROJECT_Final_Report_M2.docx")
SQL = open(os.path.join(ROOT, "project.sql"), encoding="utf-8").read()
UPD = open(os.path.join(ROOT, "updates.sql"), encoding="utf-8").read()

d = docx.Document(SRC)
body = d.element.body
FONT = "Times New Roman"
fig_no = [2]          # M1 already has Figure 1 and Figure 2
tab_no = [0]

# ------------------------------------------------------------ title page
for p in d.paragraphs[:8]:
    for r in p.runs:
        if "Milestone 1 Report" in r.text:
            r.text = r.text.replace("Milestone 1 Report", "Final Report (Milestone 1 + Milestone 2)")

# ------------------------------------------------------------ cut References (re-added at end)
ref_idx = next(i for i, el in enumerate(body) if el.tag == qn("w:p")
               and "".join(t.text or "" for t in el.iter(qn("w:t"))).strip() == "6. References")
tail = [el for el in list(body)[ref_idx:] if el.tag != qn("w:sectPr")]
for el in tail:
    body.remove(el)


# ------------------------------------------------------------ helpers
def _font(run, size=12, bold=None, italic=None, name=FONT, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def H(text, level):
    p = d.add_paragraph(style=f"Heading {level}")
    _font(p.add_run(text), {2: 16, 3: 14, 4: 12}[level])
    return p


def P(text="", bold_lead=None, size=11, italic=False, align=None):
    p = d.add_paragraph(style="normal")
    p.paragraph_format.space_after = Pt(4)
    if bold_lead:
        _font(p.add_run(bold_lead), size, bold=True)
    _font(p.add_run(text), size, italic=italic)
    if align:
        p.alignment = align
    return p


def BUL(items):
    for it in items:
        p = d.add_paragraph(style="normal")
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.first_line_indent = Inches(-0.2)
        if isinstance(it, tuple):
            _font(p.add_run("•  " + it[0]), 11, bold=True)
            _font(p.add_run(it[1]), 11)
        else:
            _font(p.add_run("•  " + it), 11)


def _shade(el, fill):
    pr = el.get_or_add_tcPr() if hasattr(el, "get_or_add_tcPr") else el.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pr.append(shd)


def CODE(text):
    for line in text.strip("\n").split("\n"):
        p = d.add_paragraph(style="normal")
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        pf.left_indent = Inches(0.1)
        _shade(p._p, "F2F2F2")
        _font(p.add_run(line if line else " "), 8.5, name="Consolas")
    d.add_paragraph(style="normal")


def TABLE(header, rows, widths=None, caption=None, size=10):
    t = d.add_table(rows=1, cols=len(header))
    tblPr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single"); b.set(qn("w:sz"), "4"); b.set(qn("w:space"), "0"); b.set(qn("w:color"), "000000")
        borders.append(b)
    tblPr.append(borders)
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        _font(c.paragraphs[0].add_run(str(h)), size, bold=True)
        _shade(c._tc, "F2F2F2")
    for r in rows:
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = ""
            _font(cells[i].paragraphs[0].add_run("" if v is None else str(v)), size)
    for row in t.rows:
        for cell in row.cells:
            for cp in cell.paragraphs:
                cp.paragraph_format.space_before = Pt(1)
                cp.paragraph_format.space_after = Pt(1)
                cp.paragraph_format.line_spacing = 1.0
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Inches(w)
    if caption:
        tab_no[0] += 1
        P(f"Table {tab_no[0]}. {caption}", size=10, italic=True)
    else:
        d.add_paragraph(style="normal")
    return t


CROP = os.path.join(A, "cropped")
os.makedirs(CROP, exist_ok=True)


def crop(path):
    """Trim the empty side margins from browser screenshots."""
    from PIL import Image
    folder = os.path.dirname(path)
    if folder not in (SC, SC2):
        return path                      # tool window captures are used as they are
    im = Image.open(path)
    w, h = im.size
    box = (100, 0, w - 100, h)          # taskbar already trimmed from the first-round shots
    out = os.path.join(CROP, os.path.basename(path))
    im.crop(box).save(out)
    return out


def _cap(caption, para=None):
    fig_no[0] += 1
    para = para or d.add_paragraph(style="normal")
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(para.add_run(f"Figure {fig_no[0]}. {caption}"), 9, italic=True)
    return para


def FIG(path, caption, width=5.2, raw=False):
    if not os.path.exists(path):
        raise FileNotFoundError(path)
    p = d.add_paragraph(style="normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(path if raw else crop(path), width=Inches(width))
    _cap(caption)


def PAIR(items, raw=False):
    """Lay figures two per row in a borderless table."""
    for i in range(0, len(items), 2):
        chunk = items[i:i + 2]
        if len(chunk) == 1:
            FIG(chunk[0][0], chunk[0][1], width=3.6, raw=raw)
            continue
        t = d.add_table(rows=1, cols=2)
        for cell, (path, caption) in zip(t.rows[0].cells, chunk):
            cell.width = Inches(3.25)
            p0 = cell.paragraphs[0]
            p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p0.add_run().add_picture(path if raw else crop(path), width=Inches(2.95))
            _cap(caption, cell.add_paragraph(style="normal"))
            for cp in cell.paragraphs:
                cp.paragraph_format.space_before = Pt(0)
                cp.paragraph_format.space_after = Pt(2)
        d.add_paragraph(style="normal")


def SHOT(name):
    """'n:name' is a new-feature screenshot (screens2); a plain name is from the first round."""
    if name.startswith("n:"):
        return os.path.join(SC2, name[2:] + ".png")
    return os.path.join(SC, name + ".png")


def sql_block(start_pat, end_pat=None, src=None):
    """Return a slice of project.sql (or updates.sql) from start_pat up to end_pat (exclusive)."""
    src = src or SQL
    s = src.index(start_pat)
    e = src.index(end_pat, s + len(start_pat)) if end_pat else len(src)
    return src[s:e].rstrip()


def PAGEBREAK():
    p = d.add_paragraph(style="normal")
    r = p.add_run()
    br = OxmlElement("w:br"); br.set(qn("w:type"), "page")
    r._element.append(br)


import sys
sys.path.insert(0, os.path.join(ROOT, "PythonApplication1"))
from config import DB  # noqa: E402  (password comes from config_local.py, which is not committed)

db = psycopg2.connect(**DB)
cur = db.cursor()


def rows(sql):
    cur.execute(sql)
    return cur.fetchall()


# =================================================================== 5.4 - 5.9
H("5.4 DDL and constraints", 3)
P("The database is built by two scripts run in order. project.sql creates the pgcrypto extension (used for "
  "password hashing), the ten tables of the relational schema, two supporting tables, four indexes, six views, "
  "six routines, four triggers and the sample data. updates.sql, run after it, adds the changes made while finishing "
  "the application: gap-free challan and invoice numbering (the two original sequences are dropped), and three new "
  "procedures for moving a batch, recording the outcome of a quality complaint and editing a payment. In total the "
  "database has nine routines (four functions and five procedures). Everything was created and tested in pgAdmin 4 "
  "on PostgreSQL 18 in a database named pharma_db.")
P("A representative DDL statement is shown below; the other tables follow the same pattern.")
CODE(sql_block("CREATE TABLE batch (", "CREATE TABLE sales_order ("))

P("Constraints used in every table:", bold_lead="")
TABLE(["Table", "Primary key", "Foreign keys (ON DELETE)", "UNIQUE", "CHECK / NOT NULL / DEFAULT"], [
    ["supplier", "supplier_id (SERIAL)", "none", "none", "supplier_type IN ('Local','Foreign'); supplier_name NOT NULL"],
    ["warehouse", "warehouse_id", "none", "warehouse_name", "has_cold_storage, handles_controlled NOT NULL DEFAULT FALSE"],
    ["material", "material_id", "none", "material_name", "storage_type IN ('Ambient','Cold') DEFAULT 'Ambient'; reorder_level >= 0"],
    ["customer", "customer_id", "none", "drug_license_no", "credit_days >= 0 DEFAULT 30; account_status IN ('Active','Blocked'); customer_type IN ('Repeat','Occasional')"],
    ["batch", "batch_id", "material_id, supplier_id, warehouse_id (RESTRICT)", "(material_id, manufacturer_name, batch_number)",
     "quantity_received > 0; landing_cost_per_unit >= 0; expiry_date > manufacturing_date; quality_status IN ('Approved','Quarantined')"],
    ["sales_order", "order_id", "customer_id (RESTRICT)", "none",
     "inquiry_channel IN ('Call','Email'); order_status IN (6 states); quotation_date >= inquiry_date; accepted_date needs and follows quotation_date"],
    ["order_item", "(order_id, material_id)", "order_id (CASCADE), material_id (RESTRICT)", "via PK: one line per material",
     "quantity_requested > 0; quoted_unit_price >= 0"],
    ["dispatch", "dispatch_id", "order_id (RESTRICT)", "challan_no, invoice_no", "due_date >= invoice_date"],
    ["dispatch_item", "(dispatch_id, batch_id)", "dispatch_id (CASCADE), batch_id (RESTRICT)", "via PK", "quantity_dispatched > 0"],
    ["payment", "payment_id", "dispatch_id (RESTRICT)", "none", "amount_received > 0; payment_date DEFAULT CURRENT_DATE"],
], widths=[1.0, 1.1, 1.5, 1.2, 2.2], caption="Keys and constraints of the ten schema tables", size=9)
P("Why these choices: surrogate SERIAL keys keep foreign keys short and stable; the natural candidate keys from "
  "Milestone 1 (drug licence number, challan and invoice numbers, and material + manufacturer + batch number) are "
  "enforced with UNIQUE. The two bridge tables use composite primary keys, which also enforces BR8 (a material "
  "appears at most once per order). Order lines and dispatch lines are deleted with their parent (CASCADE), while "
  "every other foreign key uses the default RESTRICT so that, for example, a customer with orders cannot be deleted "
  "(the application shows a readable message, see Section 7.3). Date-order CHECKs stop impossible records such as an "
  "expiry before manufacture or an acceptance before the quotation.")
PAIR([(os.path.join(TL, "pg_01_tree_procedures_tables.png"), "pgAdmin: updates.sql in the Query Tool; the five procedures and twelve tables"),
      (os.path.join(TL, "pg_09_constraints.png"), "pgAdmin: constraint summary from information_schema")])

H("5.5 Supporting tables, numbering and indexes", 3)
TABLE(["Object", "Purpose"], [
    ["app_user (user_id, username UNIQUE, password_hash, full_name, role)",
     "Application logins. role IN ('Admin','Sales','Warehouse','Accounts'). Passwords are stored as bcrypt hashes "
     "made with pgcrypto crypt(password, gen_salt('bf')); they are never stored in plain text."],
    ["app_setting (setting_key PK, setting_value)",
     "Configurable values. near_expiry_days = 90 drives the near-expiry alert (BR16) and can be changed by the Admin on the Reports screen."],
    ["Challan / invoice numbering (in fn_create_dispatch)",
     "Numbers have the form CH-2026-0001 / INV-2026-0001. project.sql first used two sequences, but a sequence value is "
     "used up even when the dispatch fails, which left gaps. updates.sql drops the sequences: the function now takes an "
     "advisory lock (so two users cannot get the same number) and uses the highest number of that year + 1, so a "
     "refused dispatch no longer skips a number."],
    ["idx_batch_material, idx_dispatch_order, idx_ditem_batch, idx_payment_dispatch",
     "Indexes on the foreign keys used most in joins (stock per material, dispatches per order, dispatch lines per batch, payments per invoice)."],
], widths=[2.6, 4.4], caption="Supporting objects (not ER entities)")

H("5.6 Views", 3)
P("Derived values (quantity available, invoice amount, amount paid, balance and payment status) are never typed in "
  "or stored (BR20). Six views calculate them and the application reads from the views.")
TABLE(["View", "What it returns", "Used on"], [
    ["v_batch_stock", "Every batch with material and warehouse names and quantity_available = received - SUM(dispatched)", "Stock, Batch detail, Reports; also used inside triggers and fn_suggest_fifo"],
    ["v_near_expiry", "Batches with stock left whose days to expiry <= app_setting.near_expiry_days", "Dashboard, Reports"],
    ["v_material_stock", "Usable stock per material (approved and not expired) and a needs_reorder flag (<= reorder_level)", "Dashboard, Reports"],
    ["v_invoice_summary", "Per dispatch: invoice amount (qty x quoted price), amount paid, balance and Paid/Partial/Unpaid", "Order view, Challan/Invoice, Payments, Reports; used by sp_record_payment"],
    ["v_overdue", "Invoices with balance > 0 whose due date has passed, with days overdue", "Dashboard, Reports"],
    ["v_top_suppliers", "Batches, quantity and value supplied per supplier", "Reports"],
], widths=[1.4, 3.6, 2.0], caption="Views")
CODE(sql_block("CREATE VIEW v_batch_stock AS", "CREATE VIEW v_near_expiry AS"))
PAIR([(os.path.join(TL, "pg_03_v_batch_stock.png"), "pgAdmin: querying v_batch_stock"),
      (os.path.join(TL, "pg_04_v_invoice_summary.png"), "pgAdmin: v_invoice_summary (all amounts calculated)")])

H("5.7 Stored functions and procedures", 3)
TABLE(["Routine", "Type", "Purpose", "Called from"], [
    ["fn_receive_batch(...) RETURNS INT", "Function", "Inserts a received batch and returns its id; the storage trigger checks placement.", "Receive stock"],
    ["fn_suggest_fifo(material, qty, min_expiry)", "Function (table)", "Returns approved, unexpired batches with stock, oldest received first, with a suggested quantity per batch until the required quantity is covered (window SUM). Honours the customer's minimum expiry (BR14).", "Prepare dispatch"],
    ["fn_create_dispatch(order, items JSONB, date)", "Function", "Checks the order exists and is Accepted or Partially Delivered, takes an advisory lock, gives the dispatch the next gap-free challan and invoice numbers and due date = date + customer credit days (BR19), then inserts each batch line. (Replaced by updates.sql.)", "Prepare dispatch"],
    ["sp_record_payment(dispatch, amount, date, remarks)", "Procedure", "Rejects a payment larger than the outstanding balance, otherwise inserts it.", "Invoice payments"],
    ["sp_quarantine_batch(batch)", "Procedure", "Marks a batch Quarantined after a quality complaint (BR18).", "Batch detail"],
    ["fn_batch_customers(batch)", "Function (table, SQL)", "Lists every customer, order, challan, date and quantity that received a batch (traceability, FR11).", "Batch detail"],
    ["sp_move_batch(batch, warehouse)", "Procedure (updates.sql)", "Moves a batch to another warehouse; refuses a move to the same warehouse. trg_batch_storage still checks cold / controlled storage (BR13).", "Batch detail"],
    ["sp_record_complaint_outcome(order, batch, outcome, note)", "Procedure (updates.sql)", "Checks the order really received the batch and appends 'date Quality complaint, batch X: Replacement / Taken back / Pending - note' to the order's remarks (BR18).", "Batch detail"],
    ["sp_update_payment(payment, amount, date, remarks)", "Procedure (updates.sql)", "Edits a payment; the new amount may not take the total paid above the invoice amount.", "Invoice payments"],
], widths=[1.9, 0.9, 3.0, 1.2], caption="Stored functions and procedures", size=9)
P("The gap-free numbering inside the final fn_create_dispatch (from updates.sql):")
CODE(sql_block("  -- one dispatch at a time", "  FOR v_item IN", src=UPD))
PAIR([(os.path.join(TL, "pg_05_fn_suggest_fifo.png"), "pgAdmin: fn_suggest_fifo(2, 500) splits 500 kg over the two oldest batches"),
      (os.path.join(TL, "pg_08_fn_batch_customers.png"), "pgAdmin: fn_batch_customers(1) traces batch MCC-24A01"),
      (os.path.join(TL, "pg_11_sp_move_batch_refused.png"), "pgAdmin: sp_move_batch refused by trg_batch_storage (cold batch to a non-cold store)"),
      (os.path.join(TL, "pg_12_sp_update_payment_error.png"), "pgAdmin: sp_update_payment refuses an amount above the invoice total")])

H("5.8 Triggers", 3)
TABLE(["Trigger (function)", "Fires", "Business rule enforced"], [
    ["trg_blocked_customer (trg_fn_blocked_customer)", "BEFORE INSERT or UPDATE OF order_status ON sales_order",
     "BR5: a Blocked customer cannot get a new inquiry, and an order cannot be moved to Quoted or Accepted while the customer is Blocked."],
    ["trg_batch_storage (trg_fn_batch_storage)", "BEFORE INSERT or UPDATE OF material_id, warehouse_id ON batch",
     "BR13: Cold materials only in warehouses with cold storage; controlled materials only in warehouses that handle controlled substances."],
    ["trg_dispatch_item_check (trg_fn_dispatch_item_check)", "BEFORE INSERT ON dispatch_item",
     "BR15: no expired or quarantined batch, no more than the batch has available, the batch's material must be on the order, and total dispatched may not exceed the ordered quantity."],
    ["trg_order_status (trg_fn_order_status)", "AFTER INSERT ON dispatch_item",
     "BR9: sets the order to Delivered when every line is fully dispatched, otherwise Partially Delivered."],
], widths=[2.1, 2.0, 2.9], caption="Triggers", size=9)
CODE(sql_block("-- BR13: cold-storage", "-- BR15: validate"))
PAIR([(os.path.join(TL, "pg_02_tree_triggers_views.png"), "pgAdmin: the four trigger functions and six views"),
      (os.path.join(TL, "pg_06_trigger_blocked_customer.png"), "pgAdmin: trg_blocked_customer rejects a Blocked customer")])

H("5.9 Sample data used for testing", 3)
P("The seed section of project.sql loads realistic Karachi-based test data chosen so that every rule can be "
  "seen: one Blocked customer, a cold material and a controlled material, an already expired batch, a "
  "quarantined batch, a near-expiry batch, a material below its reorder level, partly paid and overdue invoices. "
  "Dates are written relative to CURRENT_DATE so the alerts still appear whenever the script is run.")
TABLE(["Warehouse", "Address", "Cold storage", "Controlled"],
      [[a, b, "Yes" if c else "No", "Yes" if e else "No"] for a, b, c, e in
       rows("SELECT warehouse_name,address,has_cold_storage,handles_controlled FROM warehouse ORDER BY warehouse_id")],
      widths=[2.0, 2.6, 1.1, 1.1], caption="Sample warehouses")
TABLE(["Material", "Category", "Unit", "Storage", "Controlled", "Reorder level"],
      [[a, b, c, s, "Yes" if k else "No", f"{r:,.0f}"] for a, b, c, s, k, r in
       rows("SELECT material_name,category,unit_of_measure,storage_type,is_controlled,reorder_level FROM material ORDER BY material_id")],
      widths=[2.1, 1.2, 0.5, 0.8, 0.9, 1.0], caption="Sample materials")
TABLE(["Id", "Batch", "Material", "Warehouse", "Received qty", "Expiry", "Quality"],
      [[i, b, m, w, f"{q:,.0f}", str(e), s] for i, b, m, w, q, e, s in rows(
          "SELECT b.batch_id,b.batch_number,m.material_name,w.warehouse_name,b.quantity_received,b.expiry_date,b.quality_status "
          "FROM batch b JOIN material m USING(material_id) JOIN warehouse w USING(warehouse_id) WHERE b.batch_id<=12 ORDER BY 1")],
      widths=[0.4, 1.1, 1.9, 1.5, 0.9, 0.9, 0.9], caption="Seed batches (MGS-24E05 is already expired, MCC-25M10 is quarantined)", size=9)
P("Seed transactions: five orders (Delivered, Partially Delivered, Quoted and Inquiry states), four dispatches created "
  "through fn_create_dispatch so that the triggers ran on the seed data too, and three payments recorded through "
  "sp_record_payment. Test logins (password for all four: Pass@123): admin, sales, warehouse and accounts, one per role. "
  "Further records (for example orders 9 and 11, batch MGS-26A01 and challan CH-2026-0008) were created through the "
  "application while testing and appear in the screenshots in Section 7.")

# =================================================================== 6
H("6. Application Design and Flow", 2)
H("6.1 Development framework", 3)
P("The application is a server-rendered web application written in Python 3.14 with the Flask 3.1 framework, "
  "developed as a Visual Studio 2022 Python project (PythonApplication1). Pages are Jinja2 HTML templates (17 files in "
  "templates/) that all extend base.html, which holds the navigation bar, flash messages and the CSS. "
  "The browser sends normal GET requests to read pages and POST requests from HTML forms to change data, so no "
  "separate front-end framework is needed. Flask was chosen because it is light, its routing maps one URL to one "
  "Python function, and it works directly with the psycopg2 PostgreSQL driver.")
TABLE(["Layer", "Technology", "Role"], [
    ["Database", "PostgreSQL 18 (pharma_db), pgcrypto", "Tables, constraints, views, functions, procedures, triggers; password hashing"],
    ["Data access", "psycopg2-binary 2.9", "Opens connections, sends parameterised SQL, returns rows as dictionaries"],
    ["Application", "Flask 3.1 (app.py, 671 lines; config.py)", "31 routes, login and role checks, form handling, error handling"],
    ["Presentation", "Jinja2 templates + HTML/CSS", "17 templates; print-friendly challan/invoice page"],
    ["Tools", "Visual Studio 2022, pgAdmin 4, Microsoft Edge", "Coding, running SQL, testing"],
], widths=[1.3, 2.3, 3.4], caption="Technology stack")

H("6.2 How the application connects to PostgreSQL", 3)
P("The connection settings are kept out of app.py in config.py. It builds a DB dictionary (host, port, database, "
  "user, password) and the Flask SECRET_KEY, taking each value from an environment variable, else from a private "
  "file config_local.py, else from a placeholder. config_local.py holds the real password and is listed in "
  ".gitignore, so the password is not stored in the shared source code. app.py only does "
  "'from config import DB, SECRET_KEY'. A helper connect() opens a psycopg2 "
  "connection whose cursors return each row as a Python dictionary (RealDictCursor), so templates can use column "
  "names directly. A second helper query() runs one statement, fetches all rows, one row or nothing, commits when "
  "asked and always rolls back on error and closes the connection.")
PAIR([(os.path.join(TL, "vs_01_config.png"), "Visual Studio 2022: config.py reads the settings (password kept in config_local.py)"),
      (os.path.join(TL, "vs_02_app_connection.png"), "Visual Studio 2022: connect() and query() helpers in app.py")])
BUL([
    ("Parameterised SQL. ", "Every user value is passed as a %s parameter, which protects against SQL injection. "
     "The only names built into SQL text (table and column names on the master-data screens) come from a fixed "
     "dictionary in the code, never from the user."),
    ("Transactions. ", "Creating an inquiry inserts the sales_order row and all its order_item rows on one connection "
     "and commits once, so a failure leaves nothing half-saved. Dispatches are created inside fn_create_dispatch, so the "
     "dispatch header and its lines are one atomic statement."),
    ("Business logic in the database. ", "The application calls the stored routines (SELECT fn_...(), CALL sp_...()) "
     "and lets the triggers enforce the rules, so the same rules apply in pgAdmin and in the app."),
    ("Error handling. ", "A Flask error handler catches every psycopg2 error, turns the SQLSTATE into a readable "
     "message (23505 unique, 23503 foreign key, 23514 check, 23502 not null; trigger and procedure messages are shown "
     "as written) and returns the user to the page they came from with a yellow message bar. Before redirecting, "
     "keep_form() saves the submitted values in the session, so the form comes back filled in and the user only "
     "corrects the wrong field."),
    ("Login. ", "SELECT username, role FROM app_user WHERE username = %s AND password_hash = crypt(%s, password_hash); "
     "the role is stored in the Flask session and a login_required(...roles) decorator protects every route."),
])
TABLE(["Screen group", "Admin", "Sales", "Warehouse", "Accounts"], [
    ["Dashboard, Orders list, Order view, Reports", "Yes", "Yes", "Yes", "Yes"],
    ["New inquiry, edit order lines, Quote / Accept / Cancel", "Yes", "Yes", "-", "-"],
    ["Stock, Batch detail", "Yes", "Read", "Yes", "-"],
    ["Receive stock, Prepare dispatch, Move batch, Quarantine, complaint outcome", "Yes", "-", "Yes", "-"],
    ["Release a quarantined batch, change near-expiry threshold, Users", "Yes", "-", "-", "-"],
    ["Payments: record, edit, delete", "Yes", "-", "-", "Yes"],
    ["Customers (master data)", "Edit", "Read", "-", "Read"],
    ["Suppliers, Warehouses", "Edit", "-", "Read", "-"],
    ["Materials", "Edit", "Read", "Read", "-"],
], widths=[3.0, 0.8, 0.8, 1.0, 0.9], caption="Role-based access implemented with login_required (FR13)", size=9.5)

H("6.3 How to run the application", 3)
BUL([
    "Create a database named pharma_db in pgAdmin and run project.sql in it, then run updates.sql.",
    "Install the two Python packages:  pip install flask psycopg2-binary",
    "Create PythonApplication1/config_local.py containing DB_PASSWORD = \"your PostgreSQL password\" "
    "(or set the DB_PASSWORD environment variable).",
    "Run app.py (F5 in Visual Studio, or python app.py) and open http://localhost:5000 in a browser.",
    "Log in as admin, sales, warehouse or accounts (password Pass@123).",
])

H("6.4 UI wireframes", 3)
P("The wireframes below were drawn before building the pages; each page keeps the same layout: navigation bar, "
  "message bar, title, a summary box, then tables and a form.")
PAIR([(os.path.join(DG, f + ".png"), c) for f, c in [
    ("wf_1_login", "Wireframe: Login"), ("wf_2_dashboard", "Wireframe: Dashboard"),
    ("wf_3_order_view", "Wireframe: Order view"), ("wf_4_dispatch", "Wireframe: Prepare dispatch")]], raw=True)

H("6.5 Flow diagram of the main user journeys", 3)
P("The main journey follows the business process Hassaan described: inquiry -> quotation -> acceptance -> "
  "dispatch with challan and invoice -> payment. Stock enters through Receive stock and is watched from the "
  "Dashboard, Stock and Reports screens. Colours show which roles can open each screen.")
FIG(os.path.join(DG, "flow_diagram.png"), "Flow diagram of the main user journeys", width=6.5, raw=True)

# =================================================================== 7
H("7. Screen-by-Screen Functionality and SQL Queries", 2)
P("All screenshots below are real screen captures of the running application in Microsoft Edge "
  "(http://localhost:5000) and of Visual Studio 2022 and pgAdmin 4, taken on 4 and 5 December 2026. The second set "
  "shows the features added after the first round of testing (user management, editing order lines, choosing a "
  "specific batch, moving batches, complaint outcomes and editing or deleting payments).")


def SCREEN(title, purpose, actions, nav, sql, crud, shots, vs=None):
    H(title, 3)
    P(purpose, bold_lead="Purpose: ")
    P(actions, bold_lead="User actions: ")
    P(nav, bold_lead="Navigation: ")
    P(crud, bold_lead="CRUD: ")
    P("SQL used:", bold_lead="")
    CODE(sql)
    items = [(SHOT(n), c) for n, c in shots]
    if vs:
        items.append((os.path.join(TL, vs[0]), vs[1]))
    PAIR(items)


SCREEN("7.1 Login (/login)",
       "Identify the user and their role.",
       "Enter username and password, press Login. A wrong password shows 'Wrong username or password'.",
       "Start page of the app (/ and /login). On success the user goes to the Dashboard. Logout (nav bar) clears the session and returns here.",
       """SELECT username, role FROM app_user
WHERE username = %s AND password_hash = crypt(%s, password_hash);   -- bcrypt check in pgcrypto""",
       "Read (app_user).",
       [("01_login", "Login screen"), ("02_login_error", "Wrong password")])

SCREEN("7.2 Dashboard (/dashboard)",
       "Give every user the day's alerts at a glance: order counts by status, near-expiry batches, materials at or "
       "below reorder level and overdue invoices (FR4, FR8, FR10).",
       "Read only. The navigation bar shows only the screens the logged-in role may open.",
       "Reached after login and from the Dashboard link; links to every other screen through the nav bar.",
       """SELECT * FROM v_near_expiry;
SELECT * FROM v_material_stock WHERE needs_reorder;
SELECT * FROM v_overdue;
SELECT order_status, COUNT(*) AS n FROM sales_order GROUP BY order_status ORDER BY order_status;""",
       "Read (views over batch, dispatch_item, material, dispatch, payment, sales_order).",
       [("n:01_dashboard_admin_users_nav", "Dashboard as Admin (all menu items, including Users)"),
        ("32_dashboard_accounts_nav", "Dashboard as Accounts (fewer menu items)")])

SCREEN("7.3 Master data: Customers, Suppliers, Materials, Warehouses (/m/<name>)",
       "Maintain the four reference tables (FR1). One generic route and one template serve all four; the fields of "
       "each table are listed in a MASTERS dictionary in app.py. Admin can add, edit and delete; other roles only read. "
       "Blocking or unblocking a customer (BR5) is done here by editing the customer's Status.",
       "Add a record with the form under the table; click Edit to load a row into the form and Update; click Delete "
       "(with a confirm box). Duplicate unique values, invalid CHECK values and deletes of linked records are refused "
       "with a readable message.",
       "From the nav bar (Customers, Suppliers, Materials, Warehouses). Each save returns to the same list.",
       """-- READ
SELECT * FROM {table} ORDER BY {order_column};
-- CREATE
INSERT INTO {table} (col1, col2, ...) VALUES (%s, %s, ...);
-- UPDATE
UPDATE {table} SET col1 = %s, col2 = %s, ... WHERE {pk} = %s;
-- DELETE (refused by the foreign keys if the row is in use)
DELETE FROM {table} WHERE {pk} = %s;""",
       "Create, Read, Update and Delete on customer, supplier, material and warehouse.",
       [("08_master_supplier_add_form", "CREATE: adding a test supplier"),
        ("10_master_supplier_edit_form", "UPDATE: editing the supplier's phone"),
        ("13_master_customer_delete_blocked_fk", "DELETE refused by a foreign key (customer has orders)")],
       vs=("vs_03_master_crud.png", "Visual Studio: generic master-data CRUD routes"))

SCREEN("7.4 Stock by batch (/stock)",
       "Show current stock per batch with warehouse, expiry and status (FR3).",
       "Search by material or batch number; choose 'In stock only' or 'All batches'; open a batch with Details. "
       "Each row is marked OK, Expired or Quarantined.",
       "From the nav bar (Admin, Warehouse, Sales). Details goes to Batch detail.",
       """SELECT *, CASE WHEN expiry_date < CURRENT_DATE THEN 'Expired'
                 WHEN quality_status = 'Quarantined' THEN 'Quarantined' ELSE 'OK' END AS state
FROM v_batch_stock
WHERE (material_name ILIKE %s OR batch_number ILIKE %s)
  AND quantity_available > 0               -- only when 'In stock only' is chosen
ORDER BY material_name, received_date, batch_id;""",
       "Read.",
       [("14_stock_available", "Stock, in-stock batches only"),
        ("15_stock_all", "Stock, all batches (expired and quarantined batches flagged)")])

SCREEN("7.5 Receive stock (/receive)",
       "Record a stock receipt as a new batch with supplier, manufacturer, dates, quantity, landing cost, COA "
       "reference and warehouse (FR2, BR11).",
       "Fill in the form and Save batch. Materials marked [cold] or [controlled] and warehouses marked the same help "
       "the user pick a valid warehouse; if they do not, trg_batch_storage refuses the batch.",
       "From the nav bar (Admin, Warehouse). After saving, the user is taken to the new batch's detail page.",
       """-- drop-down lists
SELECT material_id, material_name, storage_type, is_controlled FROM material ORDER BY material_name;
SELECT supplier_id, supplier_name FROM supplier ORDER BY supplier_name;
SELECT warehouse_id, warehouse_name, has_cold_storage, handles_controlled FROM warehouse ORDER BY warehouse_name;
-- save (function; trigger trg_batch_storage runs on the INSERT inside it)
SELECT fn_receive_batch(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) AS id;""",
       "Create (batch); Read (material, supplier, warehouse).",
       [("18_receive_form_filled", "Receiving Magnesium Stearate batch MGS-26A01"),
        ("17_receive_trigger_rejects_cold", "trg_batch_storage refuses a cold material in a non-cold store")])

SCREEN("7.6 Batch detail, moving a batch and quality complaints (/batch/<id>)",
       "Show all details of one batch; move it to another warehouse (BR13); after a quality complaint, quarantine it, "
       "list every customer who received it and record what was done for each customer (FR11, BR18).",
       "Move batch (Admin, Warehouse): choose a warehouse; a cold or controlled batch can only go to a suitable store. "
       "Quarantine (Admin, Warehouse) with a confirm box; while quarantined, each customer row has an outcome form "
       "(Replacement, Taken back or Pending, plus a note) whose text is added to that order's remarks. Release "
       "(Admin only). Quarantined batches are no longer suggested or accepted for dispatch.",
       "From Stock (Details) or after Receive stock. Back through the nav bar.",
       """SELECT * FROM v_batch_stock WHERE batch_id = %s;
SELECT coa_reference, landing_cost_per_unit, manufacturing_date FROM batch WHERE batch_id = %s;
SELECT * FROM fn_batch_customers(%s);                                    -- traceability
SELECT order_id, remarks FROM sales_order WHERE order_id = ANY(%s);     -- outcomes so far
SELECT warehouse_id, warehouse_name, has_cold_storage, handles_controlled FROM warehouse ORDER BY warehouse_name;
CALL sp_move_batch(%s, %s);                                              -- Move batch
CALL sp_quarantine_batch(%s);                                            -- Quarantine
CALL sp_record_complaint_outcome(%s, %s, %s, %s);                        -- Save outcome
UPDATE batch SET quality_status = 'Approved' WHERE batch_id = %s;       -- Release (Admin)""",
       "Read; Update (batch.warehouse_id, batch.quality_status, sales_order.remarks).",
       [("n:19_batch_move_cold_refused", "Moving cold batch FLV-25K02 to Korangi is refused by trg_batch_storage"),
        ("n:21_batch_moved", "MGS-26A01 moved to SITE Cold Store"),
        ("n:23_batch_outcome_saved", "LAC-25D02 quarantined; outcome 'Replacement' saved for order 11")],
       vs=("vs_04_batch_move_outcome.png", "Visual Studio: batch detail, move and complaint-outcome routes"))

SCREEN("7.7 Orders list (/orders)",
       "List all inquiries and orders with their status (FR5).",
       "Filter by status; open an order; Admin and Sales see '+ New inquiry'.",
       "From the nav bar. Open goes to Order view; + New inquiry goes to New inquiry.",
       """SELECT so.order_id, c.company_name, so.inquiry_date, so.inquiry_channel, so.order_status,
       (SELECT COUNT(*) FROM order_item oi WHERE oi.order_id = so.order_id) AS items
FROM sales_order so JOIN customer c ON c.customer_id = so.customer_id
WHERE so.order_status = %s            -- only when a status filter is chosen
ORDER BY so.order_id DESC;""",
       "Read.",
       [("22_orders_list", "Orders list")])

SCREEN("7.8 New inquiry (/orders/new)",
       "Record a customer inquiry received by call or email with up to six materials, the negotiated unit price "
       "per line (BR7) and an optional minimum expiry the customer wants (BR14).",
       "Choose customer and channel, fill the lines, Save inquiry. The app refuses an empty order and a material "
       "entered twice; the database refuses Blocked customers (trg_blocked_customer).",
       "From Orders (+ New inquiry). After saving, the user is taken to Order view.",
       """SELECT customer_id, company_name, account_status FROM customer ORDER BY company_name;
SELECT material_id, material_name, unit_of_measure FROM material ORDER BY material_name;
-- one transaction:
INSERT INTO sales_order (customer_id, inquiry_channel, remarks) VALUES (%s,%s,%s) RETURNING order_id;
INSERT INTO order_item (order_id, material_id, quantity_requested, quoted_unit_price, min_expiry_required)
VALUES (%s,%s,%s,%s,%s);     -- once per line
COMMIT;""",
       "Create (sales_order, order_item); Read (customer, material).",
       [("23_order_blocked_customer_trigger", "Inquiry for Blocked customer Delta Remedies refused by trg_blocked_customer"),
        ("24_order_new_form", "New inquiry for Bright Health Labs: 50 kg Povidone K30 and 30 kg Sodium Benzoate")])

SCREEN("7.9 Order view (/orders/<id>)",
       "Follow one order from inquiry to delivery (BR6, BR9): its status and dates, its lines with the quantity "
       "already dispatched, and its dispatches with invoice status.",
       "Sales/Admin: while the order is an Inquiry or Quoted, change a line's quantity, price or minimum expiry "
       "(Save), remove a line (an order must keep at least one), or add another material; then Mark as quoted "
       "(Inquiry -> Quoted), Customer accepted (Quoted -> Accepted) or Cancel order. After acceptance the lines are "
       "read-only. Warehouse/Admin: Prepare dispatch (Accepted or Partially Delivered only). View opens an invoice.",
       "From Orders (Open) or after saving an inquiry. Links to Prepare dispatch and Challan/Invoice.",
       """SELECT so.*, c.company_name, c.credit_days FROM sales_order so
JOIN customer c ON c.customer_id = so.customer_id WHERE so.order_id = %s;
SELECT oi.*, m.material_name, m.unit_of_measure,
       COALESCE((SELECT SUM(di.quantity_dispatched) FROM dispatch_item di
                 JOIN dispatch d ON d.dispatch_id = di.dispatch_id
                 JOIN batch b ON b.batch_id = di.batch_id
                 WHERE d.order_id = oi.order_id AND b.material_id = oi.material_id), 0) AS dispatched
FROM order_item oi JOIN material m ON m.material_id = oi.material_id
WHERE oi.order_id = %s ORDER BY m.material_name;
SELECT * FROM v_invoice_summary WHERE order_id = %s ORDER BY dispatch_id;
-- status buttons (the WHERE stops skipping a step)
UPDATE sales_order SET order_status='Quoted',   quotation_date=CURRENT_DATE WHERE order_id=%s AND order_status='Inquiry';
UPDATE sales_order SET order_status='Accepted', accepted_date=CURRENT_DATE  WHERE order_id=%s AND order_status='Quoted';
UPDATE sales_order SET order_status='Cancelled' WHERE order_id=%s AND order_status IN ('Inquiry','Quoted','Accepted');
-- editing lines (only while Inquiry or Quoted)
INSERT INTO order_item (order_id, material_id, quantity_requested, quoted_unit_price, min_expiry_required)
VALUES (%s,%s,%s,%s,%s)
ON CONFLICT (order_id, material_id) DO UPDATE SET quantity_requested = EXCLUDED.quantity_requested,
  quoted_unit_price = EXCLUDED.quoted_unit_price, min_expiry_required = EXCLUDED.min_expiry_required;
DELETE FROM order_item WHERE order_id = %s AND material_id = %s;""",
       "Create, Read, Update, Delete (order_item); Read, Update (sales_order.order_status and dates).",
       [("n:12_order_line_added", "Order 11 (Inquiry): Lactose changed to 100 kg at 510; Povidone K30 line added"),
        ("n:14_order_accepted_locked", "After acceptance the lines are read-only"),
        ("31_order_view_partially_delivered", "After the first dispatch: Partially Delivered (set by trg_order_status)")],
       vs=("vs_05_order_lines.png", "Visual Studio: routes that save and remove order lines"))

SCREEN("7.10 Prepare dispatch (/orders/<id>/dispatch)",
       "Send all or part of an accepted order, picking batches oldest-first (FIFO, BR14) and creating the "
       "delivery challan and invoice in one step (FR6, FR7, BR10).",
       "For each material still owed, the screen lists every usable batch (approved, not expired, with stock). The "
       "batches chosen by fn_suggest_fifo are marked FIFO and their quantities are filled in. If the customer asked "
       "for a particular batch, the user clears the FIFO quantity and types the quantity next to that batch instead. "
       "A batch that expires before the customer's minimum expiry is flagged, and if stock is short the screen says "
       "by how much. The user can also send less (partial delivery), picks the dispatch date and presses Create.",
       "From Order view (Prepare dispatch). After creating, the user sees the new Challan/Invoice.",
       """SELECT * FROM fn_suggest_fifo(%s, %s, %s);      -- per order line: material, remaining qty, min expiry
SELECT * FROM v_batch_stock WHERE material_id = %s AND quality_status = 'Approved'
  AND expiry_date >= CURRENT_DATE AND quantity_available > 0 ORDER BY received_date, batch_id;   -- all choices
SELECT fn_create_dispatch(%s, %s::jsonb, %s::date) AS id;
-- e.g. fn_create_dispatch(11, '[{"batch_id":4,"qty":"100"}]', '2026-12-05')
-- inside: INSERT INTO dispatch ...; INSERT INTO dispatch_item ... (fires trg_dispatch_item_check and trg_order_status)""",
       "Create (dispatch, dispatch_item); Update (sales_order.order_status via trigger); Read (batches).",
       [("n:15_dispatch_batch_choice", "Order 11: FIFO pre-fills LAC-24C11; Povidone is short and its only batch expires too early"),
        ("n:16_dispatch_error_form_kept", "9,999 kg refused by trg_dispatch_item_check; the typed quantities are kept"),
        ("n:17_dispatch_specific_batch_filled", "Customer wants LAC-25D02: FIFO cleared, 100 kg typed against LAC-25D02")],
       vs=("vs_06_dispatch.png", "Visual Studio: prepare-dispatch route calling fn_suggest_fifo and fn_create_dispatch"))

SCREEN("7.11 Delivery challan and invoice (/dispatch/<id>)",
       "Show the printable challan/invoice for one dispatch: customer and licence, batch numbers, manufacturer, "
       "expiry and COA reference of every batch sent, prices, total, paid amount and balance (BR10).",
       "Print (the nav bar and buttons are hidden when printing); Back to order.",
       "From Prepare dispatch (after Create), Order view (View) and Invoice payments (View invoice).",
       """SELECT s.*, d.dispatch_date, c.address, c.drug_license_no FROM v_invoice_summary s
JOIN dispatch d ON d.dispatch_id = s.dispatch_id
JOIN customer c ON c.customer_id = s.customer_id WHERE s.dispatch_id = %s;
SELECT m.material_name, m.unit_of_measure, b.batch_number, b.manufacturer_name, b.expiry_date,
       b.coa_reference, di.quantity_dispatched, oi.quoted_unit_price,
       di.quantity_dispatched * oi.quoted_unit_price AS line_total
FROM dispatch_item di JOIN dispatch d ON d.dispatch_id = di.dispatch_id
JOIN batch b ON b.batch_id = di.batch_id JOIN material m ON m.material_id = b.material_id
JOIN order_item oi ON oi.order_id = d.order_id AND oi.material_id = b.material_id
WHERE di.dispatch_id = %s ORDER BY m.material_name;""",
       "Read.",
       [("n:18_dispatch_gap_free_challan", "Challan CH-2026-0008 / Invoice INV-2026-0008 from batch LAC-25D02; the refused "
         "attempt did not use up a number; due date = invoice date + 30 credit days")])

SCREEN("7.12 Invoices and payments (/payments)",
       "Show what customers owe (FR8): every invoice with amount, paid, balance and status; overdue due dates in red.",
       "Switch between Outstanding only and All invoices; Open an invoice to record a payment.",
       "From the nav bar (Admin, Accounts). Open goes to Invoice payments.",
       """SELECT * FROM v_invoice_summary
WHERE balance > 0                 -- 'Outstanding only'
ORDER BY due_date, dispatch_id;""",
       "Read.",
       [("34_payments_outstanding", "Outstanding invoices")])

SCREEN("7.13 Invoice payments (/payments/<id>)",
       "Record, correct or remove the payments against one invoice and show the payment history (BR19).",
       "Enter amount, date and remarks and Save payment. The form limits the amount to the balance, and "
       "sp_record_payment refuses an over-payment even if that limit is bypassed. Each recorded payment can be "
       "corrected in place (Save, through sp_update_payment, which also refuses a total above the invoice) or "
       "deleted after a confirm box (for example a bounced cheque).",
       "From Payments (Open). View invoice goes to Challan/Invoice.",
       """SELECT * FROM v_invoice_summary WHERE dispatch_id = %s;
SELECT * FROM payment WHERE dispatch_id = %s ORDER BY payment_date, payment_id;
CALL sp_record_payment(%s, %s, %s::date, %s);                  -- Save payment
CALL sp_update_payment(%s, %s, %s::date, %s);                  -- Save on a payment row
DELETE FROM payment WHERE payment_id = %s AND dispatch_id = %s; -- Delete""",
       "Create, Read, Update, Delete (payment).",
       [("n:26_payment_edit_over_balance_error", "Editing it to 99,999,999 is refused by sp_update_payment"),
        ("n:27_payment_edited", "Corrected to 25,000 with new remarks"),
        ("n:28_payment_deleted", "Payment deleted; the invoice is Unpaid again")],
       vs=("vs_07_payments_edit.png", "Visual Studio: payment record, edit and delete routes"))

SCREEN("7.14 Reports (/reports)",
       "The reports Hassaan asked for (FR9): stock by material with reorder flag, near-expiry stock, batch details "
       "(manufacturer, dates, location), outstanding payments by customer, overdue invoices and top suppliers.",
       "Read; the Admin can change the near-expiry threshold in days (BR16).",
       "From the nav bar (all roles).",
       """SELECT * FROM v_material_stock ORDER BY material_name;
SELECT * FROM v_near_expiry;
SELECT * FROM v_batch_stock ORDER BY material_name, received_date;
SELECT customer_id, company_name, COUNT(*) AS invoices, SUM(balance) AS outstanding
FROM v_invoice_summary WHERE balance > 0
GROUP BY customer_id, company_name ORDER BY outstanding DESC;
SELECT * FROM v_overdue;
SELECT * FROM v_top_suppliers;
SELECT setting_value FROM app_setting WHERE setting_key = 'near_expiry_days';
UPDATE app_setting SET setting_value = %s WHERE setting_key = 'near_expiry_days';   -- Admin""",
       "Read; Update (app_setting).",
       [("39_reports", "Reports")])

SCREEN("7.15 Users (/users)",
       "Let the Admin manage the application logins and roles (FR13) without using pgAdmin.",
       "Add a user (username, password of at least 6 characters, full name, role); Edit to change the full name or "
       "role; type a new password and press Change password; Delete with a confirm box. The app refuses to delete "
       "the account that is logged in and refuses to remove or demote the last Admin, so the system can never be "
       "left without an Admin. Passwords are hashed with bcrypt by pgcrypto.",
       "From the nav bar (Admin only). Every action returns to the Users list.",
       """SELECT user_id, username, full_name, role FROM app_user ORDER BY username;
INSERT INTO app_user (username, password_hash, full_name, role)
VALUES (%s, crypt(%s, gen_salt('bf')), %s, %s);                                  -- Add user
UPDATE app_user SET full_name = %s, role = %s WHERE user_id = %s;                -- Edit
UPDATE app_user SET password_hash = crypt(%s, gen_salt('bf')) WHERE user_id = %s; -- Change password
SELECT COUNT(*) AS n FROM app_user WHERE role = 'Admin';                         -- last-Admin check
DELETE FROM app_user WHERE user_id = %s;                                         -- Delete""",
       "Create, Read, Update, Delete (app_user).",
       [("n:03_users_add_form", "CREATE: adding Sara Ahmed as a Sales user"),
        ("n:07_users_last_admin_error", "Demoting the only Admin is refused"),
        ("n:08_users_deleted", "DELETE: the test user removed")],
       vs=("vs_08_users.png", "Visual Studio: Users routes with the last-Admin check"))

H("7.16 Access control", 3)
P("Opening a page that the role may not use returns the user to the Dashboard with a message; the same check runs on "
  "every POST, so hiding a button is not the only protection. Figures 22 and 23 show how the nav bar itself changes with the role.")

H("7.17 CRUD summary", 3)
TABLE(["Table", "Create", "Read", "Update", "Delete"], [
    ["customer, supplier, material, warehouse", "Master data", "Many screens", "Master data", "Master data"],
    ["batch", "Receive stock (fn_receive_batch)", "Stock, Batch, Reports, Dispatch", "Move (sp_move_batch), Quarantine / Release", "-"],
    ["sales_order", "New inquiry", "Orders, Order view", "Quote / Accept / Cancel; trigger; complaint outcome in remarks", "- (orders are cancelled, not deleted)"],
    ["order_item", "New inquiry; Add line", "Order view, Dispatch", "Order view (while Inquiry/Quoted)", "Remove line; CASCADE with order"],
    ["dispatch, dispatch_item", "Prepare dispatch (fn_create_dispatch)", "Challan/Invoice, Payments", "-", "-"],
    ["payment", "Invoice payments (sp_record_payment)", "Invoice payments", "Invoice payments (sp_update_payment)", "Invoice payments"],
    ["app_setting", "-", "Reports, v_near_expiry", "Reports (Admin)", "-"],
    ["app_user", "Users (Admin)", "Login, Users", "Users: role, name, password", "Users (not self, not last Admin)"],
], widths=[1.6, 1.6, 1.4, 1.8, 1.1], caption="Where each CRUD operation happens", size=9)

# =================================================================== 8
H("8. Team Contributions", 2)
P("The work was divided equally between the three members. Each member owned one part of the database and the "
  "screens built on it, and all three took part in the client interview, the design reviews, testing and the reports.")
TABLE(["Member", "ERP", "Responsibilities and completed work"], [
    ["Javeria Khan", "31662",
     "Relational schema and DDL with all keys and constraints (5.4); dispatch and receivables logic: fn_create_dispatch "
     "with gap-free challan/invoice numbering, sp_record_payment and sp_update_payment, trg_dispatch_item_check and "
     "trg_order_status; Flask project set-up, config.py and the connection/query helpers and error handling; "
     "Prepare dispatch, Challan/Invoice and Payments screens; compiling the final report."],
    ["Maneeha Noor Raffat", "30505",
     "Stock and batch side of the database: views (v_batch_stock, v_near_expiry, v_material_stock, v_overdue, "
     "v_top_suppliers), fn_receive_batch, fn_suggest_fifo, trg_batch_storage, sp_move_batch, sp_quarantine_batch, "
     "fn_batch_customers and sp_record_complaint_outcome; sample data; Stock, Receive stock, Batch detail and "
     "Reports screens; Dashboard alerts; testing of the storage and expiry rules."],
    ["Momina Ali", "30579",
     "Orders and users side: sales_order / order_item design, trg_blocked_customer, app_user and app_setting with "
     "pgcrypto passwords; login and role-based access; Master data CRUD, Orders, New inquiry, Order view with line "
     "editing and Users screens; the HTML templates and layout, wireframes and flow diagram; screenshots and "
     "end-to-end testing of the order-to-payment flow."],
], widths=[1.8, 0.8, 4.4], caption="Team contributions")

# =================================================================== Appendix
H("Appendix A. Requirement coverage", 2)
P("Each functional requirement from Section 2.4 and where it is implemented.")
TABLE(["ID", "Requirement", "Implemented in"], [
    ["FR1", "Maintain customers, suppliers, materials, warehouses", "Master data screens (7.3)"],
    ["FR2", "Record stock receipts as batches", "Receive stock, fn_receive_batch, trg_batch_storage (7.5)"],
    ["FR3", "Stock by material, batch and warehouse", "Stock (7.4), Reports (7.14), v_batch_stock, v_material_stock"],
    ["FR4", "Near-expiry alerts with storage house", "Dashboard, Reports, v_near_expiry, configurable threshold"],
    ["FR5", "Inquiry -> quotation -> order with several materials and prices", "New inquiry, Order view (7.8, 7.9)"],
    ["FR6", "Partial dispatch, FIFO suggestion or a batch the customer asks for, minimum expiry", "Prepare dispatch, fn_suggest_fifo, trg_order_status (7.10)"],
    ["FR7", "Challan and invoice numbers per dispatch, COA reference", "fn_create_dispatch (gap-free numbering), Challan/Invoice (7.11)"],
    ["FR8", "Payments, outstanding, due dates, overdue", "Payments screens, sp_record_payment, sp_update_payment, v_invoice_summary, v_overdue"],
    ["FR9", "Reports: stock, expiry, batch, outstanding, top suppliers", "Reports (7.14)"],
    ["FR10", "Reorder-level alert", "Dashboard, Reports, v_material_stock"],
    ["FR11", "Quarantine a batch, list its customers, record the outcome", "Batch detail, sp_quarantine_batch, fn_batch_customers, sp_record_complaint_outcome (7.6)"],
    ["FR12", "Block dispatch of expired or quarantined batches", "fn_suggest_fifo filter + trg_dispatch_item_check"],
    ["FR13", "Role-based access and user management", "app_user, login_required, role-filtered nav bar, Users screen (6.2, 7.15, 7.16)"],
    ["BR13", "Correct storage when receiving or moving a batch", "trg_batch_storage, sp_move_batch (7.5, 7.6)"],
], widths=[0.5, 3.0, 3.5], caption="Requirement coverage", size=9.5)

# =================================================================== References (moved, renumbered)
for el in tail:
    body.insert(len(body) - 1, el)
for p in d.paragraphs:
    if p.text.strip() == "6. References":
        for r in p.runs:
            r.text = r.text.replace("6. References", "9. References")

d.save(OUT)
print("saved", OUT, "figures:", fig_no[0], "tables added:", tab_no[0])
