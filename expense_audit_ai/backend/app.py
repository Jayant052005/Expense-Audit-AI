import os
import sqlite3
import shutil
import hashlib
import json
import datetime
from typing import Optional, List
from fastapi import FastAPI, APIRouter, Depends, HTTPException, status, File, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse

from database.db_manager import get_db_connection, PasswordHasher
from backend.auth import get_current_user, RoleChecker, create_access_token
from agents.workflow import run_expense_audit_workflow

app = FastAPI(title="Enterprise Expense Audit Backend")

# Enable CORS for frontend API calls
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UPLOAD_DIR = os.path.join(PROJECT_ROOT, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Mount static and uploads folders
app.mount("/static", StaticFiles(directory=os.path.join(PROJECT_ROOT, "static")), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# AUTHENTICATION ROUTER
auth_router = APIRouter(prefix="/api/auth", tags=["Auth"])

@auth_router.post("/login")
def login(username: str = Form(...), password: str = Form(...)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Users WHERE username = ?", (username,))
    user = cursor.fetchone()
    conn.close()

    if not user or not PasswordHasher.verify_password(password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password credentials.")

    token = create_access_token(user["username"], user["role"], user["id"])
    
    # Log Audit Event
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.datetime.now().isoformat()
    cursor.execute("""
        INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (user["id"], "USER_LOGIN", "Users", user["id"], f"User {username} logged in successfully.", now, "127.0.0.1"))
    conn.commit()
    conn.close()

    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user["username"],
        "role": user["role"]
    }

@auth_router.post("/register")
def register(username: str = Form(...), password: str = Form(...), email: str = Form(...)):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Verify username uniqueness
    cursor.execute("SELECT id FROM Users WHERE username = ?", (username,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail="Username is already registered.")

    hashed_password = PasswordHasher.hash_password(password)
    now = datetime.datetime.now().isoformat()
    
    try:
        cursor.execute("""
            INSERT INTO Users (username, password_hash, role, email, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (username, hashed_password, "Employee", email, now))
        new_user_id = cursor.lastrowid
        conn.commit()
        
        # Log Audit Event
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (new_user_id, "USER_REGISTER", "Users", new_user_id, f"User {username} self-registered as Employee.", now, "127.0.0.1"))
        conn.commit()
        
        token = create_access_token(username, "Employee", new_user_id)
        return {
            "access_token": token,
            "token_type": "bearer",
            "username": username,
            "role": "Employee"
        }
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database registration error: {str(e)}")
    finally:
        conn.close()

# DASHBOARD ROUTER
dash_router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@dash_router.get("/stats")
def get_dashboard_stats(current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    role = current_user["role"]
    user_id = current_user["id"]

    # Filter query if user is Employee (only view own data)
    user_clause = "WHERE user_id = ?" if role == "Employee" else ""
    params = (user_id,) if role == "Employee" else ()

    # Totals
    cursor.execute(f"SELECT COUNT(*), SUM(amount) FROM Expenses {user_clause}", params)
    total_count, total_amount = cursor.fetchone()
    total_amount = total_amount or 0.0

    # Status counts
    cursor.execute(f"SELECT status, COUNT(*) FROM Expenses {user_clause} GROUP BY status", params)
    status_counts = {row["status"]: row[1] for row in cursor.fetchall()}

    # Fraud risk alerts (risk_score >= 70)
    cursor.execute(f"SELECT COUNT(*) FROM Expenses {user_clause} {'AND' if 'WHERE' in user_clause else 'WHERE'} risk_score >= 70".replace("  ", " "), params)
    fraud_alerts = cursor.fetchone()[0]

    # Category analysis
    cursor.execute(f"SELECT category, SUM(amount), COUNT(*) FROM Expenses {user_clause} GROUP BY category", params)
    category_summary = [{"category": row["category"], "amount": row[1], "count": row[2]} for row in cursor.fetchall()]

    # Recent submissions
    cursor.execute(f"""
        SELECT e.id, e.merchant, e.amount, e.status, e.risk_score, e.date, u.username
        FROM Expenses e
        JOIN Users u ON e.user_id = u.id
        {user_clause}
        ORDER BY e.created_at DESC LIMIT 5
    """, params)
    recent_submissions = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return {
        "total_claims": total_count,
        "total_amount": round(total_amount, 2),
        "approved_count": status_counts.get("Approved", 0),
        "rejected_count": status_counts.get("Rejected", 0),
        "pending_count": status_counts.get("Pending", 0),
        "review_count": status_counts.get("Review", 0),
        "fraud_alerts": fraud_alerts,
        "category_summary": category_summary,
        "recent_submissions": recent_submissions
    }

# EXPENSE CLAIMS ROUTER
expense_router = APIRouter(prefix="/api/expenses", tags=["Expenses"])

@expense_router.post("/submit")
async def submit_expense(
    merchant: Optional[str] = Form(None),
    date: Optional[str] = Form(None),
    amount: Optional[float] = Form(None),
    category: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    current_user: dict = Depends(get_current_user)
):
    # Enterprise File Type & Size Validation
    saved_file_path = ""
    if file:
        filename = file.filename
        file_ext = os.path.splitext(filename)[1].lower()
        if file_ext not in [".pdf", ".png", ".jpg", ".jpeg", ".txt"]:
            raise HTTPException(status_code=400, detail="Invalid file type. Only PDF, PNG, JPG, and TXT receipt files are allowed.")
        
        # Max file size 5MB
        file.file.seek(0, 2)
        file_size = file.file.tell()
        file.file.seek(0)
        if file_size > 5 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="File too large. Maximum receipt file upload size is 5MB.")

        # Create unique filename
        unique_name = f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}_{hashlib.md5(filename.encode()).hexdigest()[:6]}{file_ext}"
        saved_file_path = os.path.join("uploads", unique_name)
        full_dest = os.path.join(PROJECT_ROOT, saved_file_path)

        with open(full_dest, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    now = datetime.datetime.now().isoformat()
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        # Create tentative record (agents will update details if file is parsed)
        # Use provided fields or placeholders if parsing is deferred
        db_merchant = merchant or "Extracting..."
        db_date = date or datetime.date.today().isoformat()
        db_amount = amount or 0.0
        db_category = category or "Other"
        db_tax = 0.0

        cursor.execute("""
            INSERT INTO Expenses (user_id, merchant, date, amount, category, tax, description, status, risk_score, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (current_user["id"], db_merchant, db_date, db_amount, db_category, db_tax, description or "", "Pending", 0, now, now))
        expense_id = cursor.lastrowid

        # Insert receipt record if file was provided
        if file:
            cursor.execute("""
                INSERT INTO Receipts (expense_id, file_path, file_hash, extracted_data, masked_data, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (expense_id, saved_file_path, "", "", "", now))
        
        conn.commit()

        # Log submission action
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (current_user["id"], "SUBMIT_EXPENSE", "Expenses", expense_id, f"User submitted expense of ${db_amount:.2f}.", now, "127.0.0.1"))
        conn.commit()
        conn.close() # Close to release SQLite lock before workflow runs

        # Trigger Multi-Agent Workflow Orchestrator
        audit_outcome = run_expense_audit_workflow(expense_id)
        return {
            "status": "success",
            "message": "Expense submitted and audited successfully.",
            "expense_id": expense_id,
            "audit_results": audit_outcome
        }

    except Exception as e:
        try:
            conn.rollback()
        except sqlite3.ProgrammingError:
            pass # Already closed
        raise HTTPException(status_code=500, detail=f"Failed to submit and audit expense: {str(e)}")
    finally:
        try:
            conn.close()
        except sqlite3.ProgrammingError:
            pass # Already closed

@expense_router.get("/all")
def get_all_expenses(current_user: dict = Depends(get_current_user)):
    role = current_user["role"]
    conn = get_db_connection()
    cursor = conn.cursor()

    if role == "Employee":
        # Scoped view
        cursor.execute("""
            SELECT e.*, u.username 
            FROM Expenses e
            JOIN Users u ON e.user_id = u.id
            WHERE e.user_id = ?
            ORDER BY e.created_at DESC
        """, (current_user["id"],))
    else:
        # Full organizational access for Manager, Auditor, Admin
        cursor.execute("""
            SELECT e.*, u.username 
            FROM Expenses e
            JOIN Users u ON e.user_id = u.id
            ORDER BY e.created_at DESC
        """)
        
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@expense_router.get("/{expense_id}")
def get_expense_details(expense_id: int, current_user: dict = Depends(get_current_user)):
    conn = get_db_connection()
    cursor = conn.cursor()

    # Get main expense
    cursor.execute("""
        SELECT e.*, u.username, u.email 
        FROM Expenses e
        JOIN Users u ON e.user_id = u.id
        WHERE e.id = ?
    """, (expense_id,))
    expense = cursor.fetchone()

    if not expense:
        conn.close()
        raise HTTPException(status_code=404, detail="Expense not found.")

    # Guard: Employee can only view their own expenses
    if current_user["role"] == "Employee" and expense["user_id"] != current_user["id"]:
        conn.close()
        raise HTTPException(status_code=403, detail="Access denied. Employees can only inspect their own claims.")

    # Get receipt info
    cursor.execute("SELECT * FROM Receipts WHERE expense_id = ?", (expense_id,))
    receipt = cursor.fetchone()
    receipt_data = dict(receipt) if receipt else None
    if receipt_data:
        # Deserialize JSON fields
        for field in ["extracted_data", "masked_data"]:
            if receipt_data.get(field):
                try:
                    receipt_data[field] = json.loads(receipt_data[field])
                except Exception:
                    pass

    # Get agent results
    cursor.execute("SELECT * FROM AgentResults WHERE expense_id = ?", (expense_id,))
    agent_results = []
    for r in cursor.fetchall():
        res_dict = dict(r)
        if res_dict.get("findings"):
            try:
                res_dict["findings"] = json.loads(res_dict["findings"])
            except Exception:
                pass
        agent_results.append(res_dict)

    conn.close()
    return {
        "expense": dict(expense),
        "receipt": receipt_data,
        "agent_results": agent_results
    }

@expense_router.post("/{expense_id}/action")
def expense_action(
    expense_id: int, 
    action: str = Form(...), # Approve, Reject, Review
    current_user: dict = Depends(RoleChecker(["Manager", "Auditor", "Administrator"]))
):
    if action not in ["Approve", "Reject", "Review"]:
        raise HTTPException(status_code=400, detail="Invalid action. Must be Approve, Reject, or Review.")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT status FROM Expenses WHERE id = ?", (expense_id,))
    expense = cursor.fetchone()
    if not expense:
        conn.close()
        raise HTTPException(status_code=404, detail="Expense not found.")

    status_map = {
        "Approve": "Approved",
        "Reject": "Rejected",
        "Review": "Review"
    }
    new_status = status_map[action]
    now = datetime.datetime.now().isoformat()

    try:
        cursor.execute("UPDATE Expenses SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, expense_id))
        
        # Log Audit event
        details = f"Manager/Auditor {current_user['username']} manually changed status from {expense['status']} to {new_status}."
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (current_user["id"], f"{action.upper()}_EXPENSE", "Expenses", expense_id, details, now, "127.0.0.1"))
        
        conn.commit()
        return {"status": "success", "message": f"Expense status updated to {new_status}."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# POLICY CRUD ROUTER
policy_router = APIRouter(prefix="/api/policies", tags=["Policies"])

@policy_router.get("")
def list_policies():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Policies")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@policy_router.post("", dependencies=[Depends(RoleChecker(["Administrator"]))])
def save_policy(
    id: Optional[int] = Form(None),
    category: str = Form(...),
    limit_amount: float = Form(...),
    rule_type: str = Form(...),
    description: str = Form(""),
    is_active: int = Form(1)
):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        now = datetime.datetime.now().isoformat()
        if id:
            # Update
            cursor.execute("""
                UPDATE Policies 
                SET category = ?, limit_amount = ?, rule_type = ?, description = ?, is_active = ?
                WHERE id = ?
            """, (category, limit_amount, rule_type, description, is_active, id))
            action_desc = f"Policy for category '{category}' updated."
        else:
            # Insert
            cursor.execute("""
                INSERT INTO Policies (category, limit_amount, rule_type, description, is_active)
                VALUES (?, ?, ?, ?, ?)
            """, (category, limit_amount, rule_type, description, is_active))
            id = cursor.lastrowid
            action_desc = f"New policy for category '{category}' created."

        conn.commit()
        # Audit Log
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (None, "UPDATE_POLICY", "Policies", id, action_desc, now, "127.0.0.1"))
        conn.commit()
        
        return {"status": "success", "message": action_desc}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

@policy_router.delete("/{policy_id}", dependencies=[Depends(RoleChecker(["Administrator"]))])
def delete_policy(policy_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT category FROM Policies WHERE id = ?", (policy_id,))
        policy = cursor.fetchone()
        if not policy:
            conn.close()
            raise HTTPException(status_code=404, detail="Policy not found.")
            
        cursor.execute("DELETE FROM Policies WHERE id = ?", (policy_id,))
        conn.commit()
        
        # Audit Log
        now = datetime.datetime.now().isoformat()
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (None, "DELETE_POLICY", "Policies", policy_id, f"Policy for '{policy['category']}' deleted.", now, "127.0.0.1"))
        conn.commit()
        
        return {"status": "success", "message": "Policy deleted successfully."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()

# ADMIN PANELS ROUTER
admin_router = APIRouter(prefix="/api/admin", tags=["Admin"])

@admin_router.get("/audit-logs", dependencies=[Depends(RoleChecker(["Auditor", "Administrator"]))])
def get_audit_logs():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT a.*, u.username 
        FROM AuditLogs a
        LEFT JOIN Users u ON a.user_id = u.id
        ORDER BY a.timestamp DESC LIMIT 100
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@admin_router.get("/users", dependencies=[Depends(RoleChecker(["Administrator"]))])
def get_users():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role, email, created_at FROM Users")
    rows = cursor.fetchall()
    conn.close()
    return [dict(row) for row in rows]

@admin_router.post("/users/{user_id}/role", dependencies=[Depends(RoleChecker(["Administrator"]))])
def update_user_role(user_id: int, role: str = Form(...)):
    if role not in ["Employee", "Auditor", "Manager", "Administrator"]:
        raise HTTPException(status_code=400, detail="Invalid role specified.")

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT username, role FROM Users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        if not user:
            conn.close()
            raise HTTPException(status_code=404, detail="User not found.")
            
        cursor.execute("UPDATE Users SET role = ? WHERE id = ?", (role, user_id))
        conn.commit()
        
        # Audit Log
        now = datetime.datetime.now().isoformat()
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (None, "UPDATE_USER_ROLE", "Users", user_id, f"Role of user '{user['username']}' updated from {user['role']} to {role}.", now, "127.0.0.1"))
        conn.commit()
        
        return {"status": "success", "message": f"User role successfully updated to {role}."}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        conn.close()


# Mount routers
app.include_router(auth_router)
app.include_router(dash_router)
app.include_router(expense_router)
app.include_router(policy_router)
app.include_router(admin_router)

# SERVE WEB APP TEMPLATE
@app.get("/", response_class=HTMLResponse)
def serve_index():
    index_path = os.path.join(PROJECT_ROOT, "templates", "index.html")
    if not os.path.exists(index_path):
        return HTMLResponse("<h2>Frontend template index.html not found.</h2>", status_code=404)
    with open(index_path, "r", encoding="utf-8") as f:
        return f.read()
