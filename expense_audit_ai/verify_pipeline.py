import os
import sys
import json
import sqlite3

# Insert project root to path
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PROJECT_ROOT)

from database.db_manager import init_db, get_db_connection
from agents.workflow import run_expense_audit_workflow

def verify():
    print("Starting automated test verification of the multi-agent audit pipeline...")
    
    # 1. Reset Database (delete database file to force clean seed)
    db_file = os.path.join(PROJECT_ROOT, "database", "expense_audit.db")
    if os.path.exists(db_file):
        try:
            os.remove(db_file)
        except PermissionError:
            print("[WARNING] Database file is currently locked. Skipping file deletion, running assertions on existing DB.")
        
    init_db()
    
    # 2. Verify pre-seeded user retrieval
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM Users")
    users_count = cursor.fetchone()[0]
    print(f"[TEST] Users count in seeded DB: {users_count}")
    assert users_count == 4, f"Expected 4 users, got {users_count}"

    cursor.execute("SELECT COUNT(*) FROM Policies")
    policies_count = cursor.fetchone()[0]
    print(f"[TEST] Policies count in seeded DB: {policies_count}")
    assert policies_count == 5, f"Expected 5 policies, got {policies_count}"
    
    # 3. Audit Expense 1 (Pre-seeded Starbucks $18.50 - Food)
    print("[TEST] Auditing Compliant Expense ID 1 (Starbucks Coffee, $18.50)...")
    res1 = run_expense_audit_workflow(1)
    print(f"[TEST] Outcome Recommendation: {res1['recommendation']} | Risk Score: {res1['risk_score']}")
    
    assert res1["recommendation"] == "Approve", f"Expected Approve, got {res1['recommendation']}"
    assert res1["risk_score"] == 10, f"Expected Risk Score 10, got {res1['risk_score']}"
    assert res1["violations_count"] == 0, "Expected 0 policy violations"
    
    # 4. Audit Expense 2 (Pre-seeded Delta flight $650.00 - Travel limit $500)
    print("[TEST] Auditing Violating Expense ID 2 (Delta Air Lines, $650.00)...")
    res2 = run_expense_audit_workflow(2)
    print(f"[TEST] Outcome Recommendation: {res2['recommendation']} | Risk Score: {res2['risk_score']}")
    
    assert res2["recommendation"] == "Review", f"Expected Review, got {res2['recommendation']}"
    assert res2["risk_score"] == 55, f"Expected Risk Score 55, got {res2['risk_score']}"
    assert res2["violations_count"] == 1, "Expected 1 policy violation"
    
    # Check Database Updates
    cursor.execute("SELECT status, risk_score FROM Expenses WHERE id = 1")
    exp1 = cursor.fetchone()
    assert exp1["status"] == "Approved"
    assert exp1["risk_score"] == 10
 
    cursor.execute("SELECT status, risk_score FROM Expenses WHERE id = 2")
    exp2 = cursor.fetchone()
    assert exp2["status"] == "Review"
    assert exp2["risk_score"] == 55

    # Check AgentResults record counts
    cursor.execute("SELECT COUNT(*) FROM AgentResults WHERE expense_id = 1")
    results1_count = cursor.fetchone()[0]
    assert results1_count == 4, f"Expected 4 agent result logs, got {results1_count}"
    
    conn.close()
    print("\n[VERIFICATION SUCCESS] All multi-agent automated validation tests passed successfully!")

if __name__ == "__main__":
    verify()
