# Pharmaceutical Excipient Inventory & Receivables Management System

CS341 Database Systems course project (Fall 2026).

A web application for a pharmaceutical excipient trading business. It covers stock received as batches,
customer inquiries and orders, FIFO dispatch with delivery challans and invoices, payments and receivables,
quality complaints with batch traceability, and role-based access.

**Team:** Javeria Khan (31662), Maneeha Noor Raffat (30505), Momina Ali (30579)

**Live demo:** https://cs341-db-project.vercel.app (log in as `admin`, `sales`, `warehouse` or `accounts`, password `Pass@123`).
The live site uses its own hosted PostgreSQL database (Neon) loaded from `project.sql` and `updates.sql`.

## Technology

- PostgreSQL 18 (tables, constraints, views, functions, procedures, triggers, pgcrypto)
- Python 3 with Flask 3 and psycopg2
- Jinja2 HTML templates
- Visual Studio 2022 (Python project) and pgAdmin 4
- Vercel (hosting) and Neon (hosted PostgreSQL) for the live demo

## Repository layout

| Path | Contents |
|------|----------|
| `project.sql` | Schema, views, routines, triggers and sample data |
| `updates.sql` | Later changes: gap-free challan/invoice numbers, `sp_move_batch`, `sp_record_complaint_outcome`, `sp_update_payment` |
| `PythonApplication1/app.py` | Flask application (routes, login, role checks) |
| `PythonApplication1/config.py` | Database settings (uses `DATABASE_URL` if set, otherwise `config_local.py` or environment variables) |
| `PythonApplication1/templates/` | HTML templates |
| `api/index.py`, `vercel.json`, `requirements.txt`, `.python-version` | Vercel deployment |
| `report_assets/` | Screenshots, diagrams and the scripts used for the project report |

## How to run

1. In pgAdmin create a database named `pharma_db`, run `project.sql`, then run `updates.sql`.
2. Install the Python packages:

   ```
   pip install flask psycopg2-binary
   ```

3. Create `PythonApplication1/config_local.py` with your own PostgreSQL password (this file is not committed):

   ```python
   DB_PASSWORD = "your_postgres_password"
   SECRET_KEY = "any-long-random-text"
   ```

   You can also set the environment variables `DB_PASSWORD`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` and `SECRET_KEY` instead.
4. Run `PythonApplication1/app.py` (F5 in Visual Studio, or `python app.py`) and open http://localhost:5000.
5. Log in as `admin`, `sales`, `warehouse` or `accounts` (password `Pass@123`).

## Deploying to Vercel

1. Import or link the repository as a Vercel project (`npx vercel link`).
2. In the project's **Storage** tab, create a Neon Postgres database and connect it to the project. This sets `DATABASE_URL`.
3. Load the database: run `project.sql`, then `updates.sql`, against the Neon connection string (for example with `psql`).
4. Deploy with `npx vercel deploy --prod`.
