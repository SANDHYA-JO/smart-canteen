# SMART CANTEEN — Smart Canteen Management System

A complete full-stack web application built with **Python (Flask)**, **SQLite**, **HTML5/CSS3**, **JavaScript**, and **Bootstrap 5** to streamline college canteen food ordering, cart management, live order tracking, and administrator operations.

---

## Project Structure

```text
smart-canteen/
├── app.py                  # Flask application, REST APIs, auth & SQLite integration
├── database.db             # Auto-generated & seeded SQLite database
├── requirements.txt        # Python dependencies
├── README.md               # Setup & usage instructions
├── templates/
│   ├── base.html           # Shared responsive layout, navbar, footer & toast system
│   ├── index.html          # Home page (hero, promo banner, popular items, about)
│   ├── login.html          # Student & separate Administrator login views
│   ├── register.html       # Student registration with validation
│   ├── menu.html           # Dynamic food menu with category filters & live search
│   ├── cart.html           # Shopping cart & server-validated order placement
│   ├── orders.html         # Real-time order tracking stepper & order history
│   └── admin.html          # Protected Admin Dashboard (KPIs, menu CRUD, order queue)
└── static/
    ├── css/style.css       # Orange, cream, white & dark green theme
    ├── js/script.js        # Shared API client, toasts, cart badge & logout helpers
    └── images/             # Local dish photography & vector food illustrations
```

---

## Setup & Execution Instructions

### 1. Navigate to the Project Directory
```powershell
cd "C:\Users\CSE&STUDENT\.gemini\antigravity\scratch\smart-canteen"
```

### 2. Activate the Virtual Environment (or Create One)
Using the pre-configured `.venv`:
```powershell
.\.venv\Scripts\Activate.ps1
```
*(Or create a fresh one and install dependencies:)*
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Run the Application
```powershell
.\.venv\Scripts\python.exe app.py
```
The server initializes `database.db` automatically on first run with sample menu items, demo accounts, and sample orders, then serves at:
- **Home Page**: http://127.0.0.1:5000/
- **Food Menu**: http://127.0.0.1:5000/menu
- **Student Login**: http://127.0.0.1:5000/login
- **Admin Login**: http://127.0.0.1:5000/admin/login

---

## Default Demo Accounts

| Role | Email / Identifier | Password |
| :--- | :--- | :--- |
| **Student** | `aarav@college.edu` (or `STU-2026-101`) | `Student@123` |
| **Administrator** | `admin@smartcanteen.edu` | `Admin@123` |

---

## Key Features & Security Guarantees
- **Password Hashing**: Uses `werkzeug.security` (`generate_password_hash` / `check_password_hash`).
- **Server-Side Price & Availability Enforcement**: Cart totals and order subtotals are always calculated from SQLite `Food_Items`; unavailable items cannot be added or ordered.
- **Order Isolation**: Students can only view, track, or cancel their own orders (`403 Forbidden` if requesting another student's order ID).
- **Role-Based Admin Access**: All `/api/admin/*` and menu mutation routes (`POST`/`PUT`/`PATCH`/`DELETE /api/menu`) strictly enforce `role == 'admin'`.
