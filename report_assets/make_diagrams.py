"""Draws the user-journey flow diagram and low-fidelity wireframes for the report."""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

OUT = os.path.join(os.path.dirname(__file__), "diagrams")
os.makedirs(OUT, exist_ok=True)

ROLE_COL = {"all": "#dfe8f3", "sales": "#e3f1e0", "wh": "#fdf0d8", "acc": "#f3e1ef", "admin": "#e8e8e8", "adm": "#dcdcf5"}


# ------------------------------------------------------------------ flow diagram
def box(ax, x, y, text, role="all", w=2.3, h=0.8):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.04",
                                fc=ROLE_COL[role], ec="#1f4e79", lw=1.3))
    ax.text(x, y, text, ha="center", va="center", fontsize=9, family="DejaVu Sans")


def arrow(ax, a, b, label=None, dy=0.4, rad=0.0):
    ax.annotate("", xy=b, xytext=a,
                arrowprops=dict(arrowstyle="-|>", color="#1f4e79", lw=1.2,
                                connectionstyle=f"arc3,rad={rad}"))
    if label:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.12, label, fontsize=7.5,
                ha="center", color="#444", style="italic")


fig, ax = plt.subplots(figsize=(15, 9.5))
ax.set_xlim(0, 15)
ax.set_ylim(0, 10)
ax.axis("off")

P = {
    "login": (1.5, 8.8), "dash": (4.5, 8.8),
    "orders": (1.5, 6.6), "new": (1.5, 5.0), "oview": (4.5, 5.0),
    "disp": (7.5, 5.0), "inv": (10.5, 5.0), "pays": (13.3, 6.6), "pview": (13.3, 5.0),
    "stock": (7.5, 8.8), "batch": (10.5, 8.8), "recv": (10.5, 7.2),
    "masters": (1.5, 2.4), "reports": (4.5, 2.4), "logout": (13.3, 8.8), "users": (7.2, 2.4),
}
box(ax, *P["login"], "Login\n(username + password)")
box(ax, *P["dash"], "Dashboard\nexpiry, reorder, overdue")
box(ax, *P["orders"], "Orders list\n(filter by status)")
box(ax, *P["new"], "New inquiry\ncustomer + up to 6 items", "sales")
box(ax, *P["oview"], "Order view\nedit lines, Quote ->\nAccept / Cancel", "sales", h=1.0)
box(ax, *P["disp"], "Prepare dispatch\nFIFO suggestion or\nchosen batch", "wh", h=1.0)
box(ax, *P["inv"], "Challan + Invoice\n(print)", "wh")
box(ax, *P["pays"], "Invoices & payments\noutstanding / all", "acc")
box(ax, *P["pview"], "Invoice payments\nrecord / edit / delete", "acc")
box(ax, *P["stock"], "Stock by batch\nsearch / filter", "wh")
box(ax, *P["batch"], "Batch detail: move,\nquarantine / release,\ncustomers + outcome", "wh", h=1.0)
box(ax, *P["recv"], "Receive stock\nnew batch", "wh")
box(ax, *P["masters"], "Customers / Suppliers /\nMaterials / Warehouses\n(add, edit, delete)", "admin", h=1.0)
box(ax, *P["reports"], "Reports\nstock, expiry, outstanding,\noverdue, top suppliers", h=1.0)
box(ax, *P["logout"], "Logout\n(nav bar, any screen)")
box(ax, *P["users"], "Users\nadd, edit role,\npassword, delete", "adm", h=1.0)

arrow(ax, (2.65, 8.8), (3.35, 8.8), "valid login")
arrow(ax, (4.5, 8.4), (1.9, 7.0), "nav bar", rad=0.1)
arrow(ax, (1.5, 6.2), (1.5, 5.4), "+ New inquiry")
arrow(ax, (2.65, 5.0), (3.35, 5.0), "save")
arrow(ax, (2.3, 6.3), (3.9, 5.4), "Open")
arrow(ax, (5.65, 5.0), (6.35, 5.0), "Accepted")
arrow(ax, (8.65, 5.0), (9.35, 5.0), "create")
arrow(ax, (11.65, 5.0), (12.15, 5.0))
arrow(ax, (13.3, 6.2), (13.3, 5.4), "Open")
arrow(ax, (5.65, 8.8), (6.35, 8.8), "nav bar")
arrow(ax, (8.65, 8.8), (9.35, 8.8), "Details")
arrow(ax, (10.5, 7.6), (10.5, 8.3), "save")
arrow(ax, (5.2, 8.4), (12.4, 6.95), "nav bar", rad=-0.15)
arrow(ax, (4.0, 8.4), (1.9, 2.9), rad=0.25)
arrow(ax, (4.5, 8.4), (4.5, 2.9), "nav bar")
arrow(ax, (5.4, 8.4), (6.6, 2.9))
arrow(ax, (4.6, 4.6), (10.3, 4.55), rad=0.25)
ax.text(7.5, 3.95, "View invoice", fontsize=7.5, ha="center", color="#444", style="italic")

# legend
lx = 9.0
for i, (k, lab) in enumerate([("all", "All roles"), ("sales", "Admin + Sales"), ("wh", "Admin + Warehouse"),
                               ("acc", "Admin + Accounts"), ("admin", "Admin (write) / others read"), ("adm", "Admin only")]):
    ax.add_patch(Rectangle((lx, 2.6 - i * 0.42), 0.35, 0.28, fc=ROLE_COL[k], ec="#1f4e79"))
    ax.text(lx + 0.5, 2.74 - i * 0.42, lab, fontsize=9, va="center")
ax.text(lx, 3.15, "Who can open the screen", fontsize=9.5, weight="bold")
ax.set_title("Main user journeys: Pharmaceutical Excipient Inventory & Receivables System", fontsize=13, weight="bold")
fig.savefig(os.path.join(OUT, "flow_diagram.png"), dpi=150, bbox_inches="tight")
plt.close(fig)


# ------------------------------------------------------------------ wireframes
def frame(title):
    fig, ax = plt.subplots(figsize=(8, 5.4))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 68)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), 100, 68, fc="white", ec="#555", lw=1.5))
    ax.add_patch(Rectangle((0, 63), 100, 5, fc="#cfcfcf", ec="#555"))
    ax.text(2, 65.5, "( )  ( )  ( )   localhost:5000/...", fontsize=8, va="center", color="#333")
    ax.set_title(title, fontsize=11, weight="bold")
    return fig, ax


def nav(ax):
    ax.add_patch(Rectangle((3, 56), 94, 5, fc="#9a9a9a", ec="#555"))
    ax.text(5, 58.5, "Dashboard | Orders | Stock | Receive | Payments | Masters... | Reports",
            fontsize=7.5, va="center", color="white")
    ax.text(95, 58.5, "user (Role) Logout", fontsize=7, va="center", ha="right", color="white")


def grid(ax, x, y, w, rows, cols, label=None):
    rh = 3.2
    if label:
        ax.text(x, y + 1.2, label, fontsize=8.5, weight="bold")
    for r in range(rows):
        for c in range(cols):
            ax.add_patch(Rectangle((x + c * w / cols, y - (r + 1) * rh), w / cols, rh,
                                   fc="#eeeeee" if r == 0 else "white", ec="#777", lw=0.7))


def btn(ax, x, y, text, w=14):
    ax.add_patch(FancyBboxPatch((x, y), w, 3.2, boxstyle="round,pad=0.3", fc="#dddddd", ec="#555"))
    ax.text(x + w / 2, y + 1.6, text, fontsize=7.5, ha="center", va="center")


def field(ax, x, y, label, w=20):
    ax.text(x, y + 1.6, label, fontsize=7.5, va="center")
    ax.add_patch(Rectangle((x + len(label) * 1.25 + 1, y), w, 3.2, fc="white", ec="#777"))


# 1 login
fig, ax = frame("Wireframe 1: Login")
ax.text(50, 52, "Pharmaceutical Excipient Inventory & Receivables System", ha="center", fontsize=10, weight="bold")
ax.add_patch(Rectangle((32, 18), 36, 28, fc="#fafafa", ec="#777"))
ax.text(35, 42, "Login", fontsize=10, weight="bold")
field(ax, 35, 34, "Username", 18)
field(ax, 35, 28, "Password", 18)
btn(ax, 35, 21, "Login", 10)
ax.text(50, 10, "Wrong credentials -> yellow message bar above the form", ha="center", fontsize=8, style="italic", color="#555")
fig.savefig(os.path.join(OUT, "wf_1_login.png"), dpi=130, bbox_inches="tight"); plt.close(fig)

# 2 dashboard
fig, ax = frame("Wireframe 2: Dashboard")
nav(ax)
ax.text(3, 51, "Dashboard", fontsize=10, weight="bold")
ax.text(3, 47.5, "Orders:  Inquiry n   Quoted n   Accepted n   Partially Delivered n   Delivered n", fontsize=7.5)
grid(ax, 3, 43, 94, 3, 6, "Near-expiry batches")
grid(ax, 3, 30, 94, 2, 3, "Materials at or below reorder level")
grid(ax, 3, 18, 94, 3, 5, "Overdue invoices")
fig.savefig(os.path.join(OUT, "wf_2_dashboard.png"), dpi=130, bbox_inches="tight"); plt.close(fig)

# 3 order view
fig, ax = frame("Wireframe 3: Order view (inquiry -> quotation -> order)")
nav(ax)
ax.text(3, 51, "Order #n - Customer name", fontsize=10, weight="bold")
ax.add_patch(Rectangle((3, 40), 94, 8, fc="#fafafa", ec="#777"))
ax.text(5, 45.5, "Status | Inquiry date (channel) | Quoted | Accepted | Credit days", fontsize=7.5)
btn(ax, 5, 41, "Mark as quoted", 18); btn(ax, 25, 41, "Customer accepted", 20); btn(ax, 47, 41, "Cancel order", 15)
ax.text(66, 42.6, "Prepare dispatch ->", fontsize=8, weight="bold")
grid(ax, 3, 35, 94, 3, 5, "Items: material | requested | unit price | min expiry | dispatched")
grid(ax, 3, 21, 94, 3, 7, "Dispatches and invoices: challan | invoice | date | amount | paid | status | View")
fig.savefig(os.path.join(OUT, "wf_3_order_view.png"), dpi=130, bbox_inches="tight"); plt.close(fig)

# 4 dispatch
fig, ax = frame("Wireframe 4: Prepare dispatch (FIFO suggestion)")
nav(ax)
ax.text(3, 51, "Dispatch for order #n - Customer", fontsize=10, weight="bold")
ax.text(3, 47.5, "Batches suggested oldest-first; expired and quarantined batches never offered", fontsize=7.5, style="italic")
for i, y in enumerate([44, 27]):
    ax.add_patch(Rectangle((3, y - 15), 94, 15, fc="#fafafa", ec="#777"))
    ax.text(5, y - 2, f"Material {i+1} - remaining qty (min expiry wanted)", fontsize=8, weight="bold")
    grid(ax, 5, y - 4, 90, 3, 5)
    ax.text(79, y - 9.4, "[ qty input ]", fontsize=7)
field(ax, 3, 6, "Dispatch date", 14)
btn(ax, 40, 6, "Create dispatch, challan and invoice", 36)
fig.savefig(os.path.join(OUT, "wf_4_dispatch.png"), dpi=130, bbox_inches="tight"); plt.close(fig)

# 5 payment
fig, ax = frame("Wireframe 5: Invoice payments")
nav(ax)
ax.text(3, 51, "Invoice INV-yyyy-nnnn - Customer", fontsize=10, weight="bold")
ax.add_patch(Rectangle((3, 43), 94, 5, fc="#fafafa", ec="#777"))
ax.text(5, 45.5, "Amount | Paid | Balance | Due date | Status | View invoice", fontsize=7.5)
grid(ax, 3, 38, 94, 4, 3, "Payments received: date | amount | remarks")
ax.add_patch(Rectangle((3, 8), 94, 13, fc="#fafafa", ec="#777"))
ax.text(5, 18, "Record payment", fontsize=8.5, weight="bold")
field(ax, 5, 11, "Amount", 12); field(ax, 30, 11, "Date", 12); field(ax, 52, 11, "Remarks", 14)
btn(ax, 80, 11, "Save payment", 15)
fig.savefig(os.path.join(OUT, "wf_5_payment.png"), dpi=130, bbox_inches="tight"); plt.close(fig)
print("done")
