import hashlib
import os
import sqlite3
import datetime
import json

DB_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(DB_DIR, "expense_audit.db")

class PasswordHasher:
    @staticmethod
    def hash_password(password: str) -> str:
        salt = os.urandom(16)
        iterations = 100000
        key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
        return f"pbkdf2_sha256${iterations}${salt.hex()}${key.hex()}"

    @staticmethod
    def verify_password(password: str, hashed: str) -> bool:
        try:
            parts = hashed.split('$')
            if len(parts) != 4 or parts[0] != 'pbkdf2_sha256':
                return False
            iterations = int(parts[1])
            salt = bytes.fromhex(parts[2])
            key = bytes.fromhex(parts[3])
            new_key = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
            return new_key == key
        except Exception:
            return False


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    # Ensure directory exists
    os.makedirs(DB_DIR, exist_ok=True)
    conn = get_db_connection()
    cursor = conn.cursor()

    # Create Users table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL,
        email TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    # Create Policies table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Policies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category TEXT NOT NULL,
        limit_amount REAL NOT NULL,
        rule_type TEXT NOT NULL,
        description TEXT,
        is_active INTEGER DEFAULT 1
    )
    """)

    # Create Expenses table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        merchant TEXT NOT NULL,
        date TEXT NOT NULL,
        amount REAL NOT NULL,
        category TEXT NOT NULL,
        tax REAL NOT NULL,
        description TEXT,
        status TEXT DEFAULT 'Pending',
        risk_score INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES Users(id)
    )
    """)

    # Create Receipts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS Receipts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        expense_id INTEGER NOT NULL,
        file_path TEXT NOT NULL,
        file_hash TEXT NOT NULL,
        extracted_data TEXT,
        masked_data TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(expense_id) REFERENCES Expenses(id)
    )
    """)

    # Create AgentResults table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS AgentResults (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        expense_id INTEGER NOT NULL,
        agent_name TEXT NOT NULL,
        status TEXT NOT NULL,
        findings TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(expense_id) REFERENCES Expenses(id)
    )
    """)

    # Create AuditLogs table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS AuditLogs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        target_table TEXT,
        target_id INTEGER,
        details TEXT,
        timestamp TEXT NOT NULL,
        ip_address TEXT,
        FOREIGN KEY(user_id) REFERENCES Users(id)
    )
    """)

    conn.commit()
    conn.close()
    
    # Seed data
    seed_data()

def seed_data():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Check if Users table is empty
    cursor.execute("SELECT COUNT(*) FROM Users")
    if cursor.fetchone()[0] == 0:
        # Generate password hash for password123
        hashed_password = PasswordHasher.hash_password("password123")
        now = datetime.datetime.now().isoformat()

        users = [
            ("employee1", hashed_password, "Employee", "employee@enterprise.com", now),
            ("auditor1", hashed_password, "Auditor", "auditor@enterprise.com", now),
            ("manager1", hashed_password, "Manager", "manager@enterprise.com", now),
            ("admin1", hashed_password, "Administrator", "admin@enterprise.com", now)
        ]
        cursor.executemany(
            "INSERT INTO Users (username, password_hash, role, email, created_at) VALUES (?, ?, ?, ?, ?)",
            users
        )

        # Seed Default Policies
        policies = [
            ("Food", 50.0, "max_limit", "Daily meal limit per transaction"),
            ("Hotel", 250.0, "max_limit", "Maximum lodging limit per night"),
            ("Travel", 500.0, "max_limit", "Maximum travel/flight limit"),
            ("Entertainment", 100.0, "max_limit", "Client entertainment limit"),
            ("Software", 150.0, "max_limit", "Monthly software subscription limit")
        ]
        cursor.executemany(
            "INSERT INTO Policies (category, limit_amount, rule_type, description) VALUES (?, ?, ?, ?)",
            policies
        )

        # Seed Sample Expenses, Receipts, AgentResults, AuditLogs
        # We will retrieve employee1, manager1, auditor1 IDs
        cursor.execute("SELECT id FROM Users WHERE username='employee1'")
        emp_id = cursor.fetchone()[0]
        cursor.execute("SELECT id FROM Users WHERE username='manager1'")
        mgr_id = cursor.fetchone()[0]

        # Expense 1: Approved Food Expense
        exp1_now = (datetime.datetime.now() - datetime.timedelta(days=5)).isoformat()
        cursor.execute("""
        INSERT INTO Expenses (user_id, merchant, date, amount, category, tax, description, status, risk_score, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (emp_id, "Starbucks Coffee", "2026-06-22", 18.50, "Food", 1.50, "Client meeting coffee", "Approved", 12, exp1_now, exp1_now))
        exp1_id = cursor.lastrowid

        # Receipt 1
        rec1_data = {"merchant": "Starbucks Coffee", "date": "2026-06-22", "amount": 18.50, "tax": 1.50, "category": "Food"}
        cursor.execute("""
        INSERT INTO Receipts (expense_id, file_path, file_hash, extracted_data, masked_data, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (exp1_id, "uploads/receipt_starbucks.txt", "hash_starbucks_12345", json.dumps(rec1_data), json.dumps(rec1_data), exp1_now))

        # AgentResults 1
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp1_id, "Receipt Extraction Agent", "Passed", json.dumps({"message": "Successfully extracted receipt parameters. Matching category 'Food'."}), exp1_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp1_id, "Expense Policy Agent", "Passed", json.dumps({"message": "Expense amount of $18.50 falls under food limit of $50.00."}), exp1_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp1_id, "Fraud Detection Agent", "Passed", json.dumps({"risk_score": 12, "duplicates_found": 0, "indicators": []}), exp1_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp1_id, "Manager Recommendation Agent", "Passed", json.dumps({"recommendation": "Approve", "reasoning": "Standard client expense, completely within policy guidelines and exhibits negligible fraud risk score (12/100)."}), exp1_now))


        # Expense 2: Rejected Travel Expense (policy violation)
        exp2_now = (datetime.datetime.now() - datetime.timedelta(days=4)).isoformat()
        cursor.execute("""
        INSERT INTO Expenses (user_id, merchant, date, amount, category, tax, description, status, risk_score, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (emp_id, "Delta Air Lines", "2026-06-21", 650.00, "Travel", 50.00, "Flight to annual summit", "Rejected", 85, exp2_now, exp2_now))
        exp2_id = cursor.lastrowid

        # Receipt 2
        rec2_data = {"merchant": "Delta Air Lines", "date": "2026-06-21", "amount": 650.00, "tax": 50.00, "category": "Travel"}
        cursor.execute("""
        INSERT INTO Receipts (expense_id, file_path, file_hash, extracted_data, masked_data, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (exp2_id, "uploads/receipt_delta.txt", "hash_delta_98765", json.dumps(rec2_data), json.dumps(rec2_data), exp2_now))

        # AgentResults 2
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp2_id, "Receipt Extraction Agent", "Passed", json.dumps({"message": "Successfully parsed flight invoice."}), exp2_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp2_id, "Expense Policy Agent", "Failed", json.dumps({"message": "Flight expense of $650.00 violates maximum Travel policy limit of $500.00 by $150.00."}), exp2_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp2_id, "Fraud Detection Agent", "Flagged", json.dumps({"risk_score": 85, "duplicates_found": 0, "indicators": ["Policy Limit Overrun (Extreme)", "Large rounded flight amount transaction"]}), exp2_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp2_id, "Manager Recommendation Agent", "Failed", json.dumps({"recommendation": "Reject", "reasoning": "Expense breaches travel limit threshold ($500.00) and displays high transaction risk (85/100). Auto-rejected."}), exp2_now))


        # Expense 3: Pending Hotel Expense
        exp3_now = (datetime.datetime.now() - datetime.timedelta(days=1)).isoformat()
        cursor.execute("""
        INSERT INTO Expenses (user_id, merchant, date, amount, category, tax, description, status, risk_score, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (emp_id, "Hilton Hotels", "2026-06-24", 185.00, "Hotel", 22.00, "Lodging for customer visit", "Pending", 25, exp3_now, exp3_now))
        exp3_id = cursor.lastrowid

        # Receipt 3
        rec3_data = {"merchant": "Hilton Hotels", "date": "2026-06-24", "amount": 185.00, "tax": 22.00, "category": "Hotel"}
        cursor.execute("""
        INSERT INTO Receipts (expense_id, file_path, file_hash, extracted_data, masked_data, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (exp3_id, "uploads/receipt_hilton.txt", "hash_hilton_55443", json.dumps(rec3_data), json.dumps(rec3_data), exp3_now))

        # AgentResults 3
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp3_id, "Receipt Extraction Agent", "Passed", json.dumps({"message": "Successfully parsed hotel billing statement."}), exp3_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp3_id, "Expense Policy Agent", "Passed", json.dumps({"message": "Hotel expense of $185.00 is within allowable daily limit of $250.00."}), exp3_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp3_id, "Fraud Detection Agent", "Passed", json.dumps({"risk_score": 25, "duplicates_found": 0, "indicators": []}), exp3_now))
        cursor.execute("""
        INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
        VALUES (?, ?, ?, ?, ?)
        """, (exp3_id, "Manager Recommendation Agent", "Passed", json.dumps({"recommendation": "Approve", "reasoning": "Legitimate business hotel lodging, within company rate limits and minimal risk score."}), exp3_now))


        # Audit Logs
        logs = [
            (emp_id, "USER_LOGIN", "Users", emp_id, "User logged in from IP 192.168.1.50", exp1_now, "192.168.1.50"),
            (emp_id, "SUBMIT_EXPENSE", "Expenses", exp1_id, "Employee submitted expense of $18.50", exp1_now, "192.168.1.50"),
            (mgr_id, "APPROVE_EXPENSE", "Expenses", exp1_id, "Manager approved expense of $18.50", exp1_now, "192.168.1.51"),
            (emp_id, "SUBMIT_EXPENSE", "Expenses", exp2_id, "Employee submitted expense of $650.00", exp2_now, "192.168.1.50"),
            (mgr_id, "REJECT_EXPENSE", "Expenses", exp2_id, "Manager rejected expense of $650.00 due to limit violation", exp2_now, "192.168.1.51")
        ]
        cursor.executemany(
            "INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address) VALUES (?, ?, ?, ?, ?, ?, ?)",
            logs
        )

        conn.commit()

    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized and seeded successfully.")
