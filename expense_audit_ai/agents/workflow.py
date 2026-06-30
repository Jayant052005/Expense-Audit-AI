import os
import sys
import sqlite3
import json
import datetime
import logging

# Ensure project root is in sys.path for robust relative/absolute imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.db_manager import get_db_connection
from agents.agents import (
    ReceiptExtractionAgent,
    ExpensePolicyAgent,
    FraudDetectionAgent,
    ManagerRecommendationAgent
)

logger = logging.getLogger("expense_audit_workflow")

def run_expense_audit_workflow(expense_id: int) -> dict:
    """
    Orchestrates the multi-agent expense claim analysis.
    Updates the database with parsed details, compliance checks, risk scores,
    and final recommendations.
    """
    logger.info(f"Starting Multi-Agent Audit Workflow for Expense ID {expense_id}")
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Fetch Expense and Receipt file path
    cursor.execute("""
        SELECT e.id, e.user_id, e.amount, e.category, e.date, e.merchant, r.file_path, r.id as receipt_id
        FROM Expenses e
        LEFT JOIN Receipts r ON r.expense_id = e.id
        WHERE e.id = ?
    """, (expense_id,))
    expense = cursor.fetchone()

    if not expense:
        conn.close()
        raise ValueError(f"Expense ID {expense_id} not found in database.")

    file_path = expense["file_path"]
    user_id = expense["user_id"]
    receipt_id = expense["receipt_id"]

    # Clear previous agent results for this expense to allow clean re-auditing
    cursor.execute("DELETE FROM AgentResults WHERE expense_id = ?", (expense_id,))
    conn.commit()

    now_str = datetime.datetime.now().isoformat()
    findings_log = {}

    try:
        # STEP 1: Receipt Extraction Agent
        extractor = ReceiptExtractionAgent()
        # If there is no receipt uploaded, mock metadata based on existing expense
        if not file_path:
            logger.info("No receipt file attached. Constructing metadata from manual input fields.")
            extracted_data = {
                "merchant": expense["merchant"],
                "date": expense["date"],
                "amount": expense["amount"],
                "tax": 0.0,
                "category": expense["category"]
            }
            masked_data = extracted_data
            file_hash = "manual_entry_hash_" + str(expense_id)
            step1_findings = "No receipt image. Utilized manually entered expense details."
            step1_status = "Passed"
        else:
            step1_res = extractor.run(file_path)
            extracted_data = step1_res["extracted_data"]
            masked_data = step1_res["masked_data"]
            file_hash = step1_res["file_hash"]
            step1_findings = step1_res["findings"]
            step1_status = step1_res["status"]

            # Update Receipts record with extracted details
            cursor.execute("""
                UPDATE Receipts 
                SET file_hash = ?, extracted_data = ?, masked_data = ?
                WHERE expense_id = ?
            """, (file_hash, json.dumps(extracted_data), json.dumps(masked_data), expense_id))
            
            # Update main expense table with values extracted from receipt (e.g. if category/amount was blank or mismatched)
            cursor.execute("""
                UPDATE Expenses 
                SET merchant = ?, date = ?, amount = ?, category = ?, tax = ?, updated_at = ?
                WHERE id = ?
            """, (extracted_data["merchant"], extracted_data["date"], extracted_data["amount"], 
                  extracted_data["category"], extracted_data["tax"], now_str, expense_id))
            conn.commit()

        findings_log["Receipt Extraction Agent"] = step1_findings
        cursor.execute("""
            INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (expense_id, extractor.name, step1_status, json.dumps({"findings": step1_findings, "extracted": extracted_data}), now_str))
        conn.commit()

        # Re-fetch latest expense details after receipt extractor updates it
        cursor.execute("SELECT amount, category, date, merchant FROM Expenses WHERE id = ?", (expense_id,))
        latest_expense = cursor.fetchone()
        amount = latest_expense["amount"]
        category = latest_expense["category"]
        date = latest_expense["date"]
        merchant = latest_expense["merchant"]


        # STEP 2: Expense Policy Agent
        policy_agent = ExpensePolicyAgent()
        step2_res = policy_agent.run(category, amount, date)
        step2_status = step2_res["status"]
        step2_findings = step2_res["findings"]
        violations = step2_res["violations"]

        findings_log["Expense Policy Agent"] = step2_findings
        cursor.execute("""
            INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (expense_id, policy_agent.name, step2_status, json.dumps({"findings": step2_findings, "violations": violations}), now_str))
        conn.commit()


        # STEP 3: Fraud Detection Agent
        fraud_agent = FraudDetectionAgent()
        step3_res = fraud_agent.run(file_hash, merchant, date, amount, violations, expense_id)
        step3_status = step3_res["status"]
        step3_findings = step3_res["findings"]
        risk_score = step3_res["risk_score"]
        risk_level = step3_res["risk_level"]
        duplicates = step3_res["duplicates"]

        findings_log["Fraud Detection Agent"] = step3_findings
        
        # Update Expense Risk Score
        cursor.execute("UPDATE Expenses SET risk_score = ? WHERE id = ?", (risk_score, expense_id))
        
        cursor.execute("""
            INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (expense_id, fraud_agent.name, step3_status, json.dumps({
            "findings": step3_findings,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "duplicates": duplicates
        }), now_str))
        conn.commit()


        # STEP 4: Manager Recommendation Agent
        mgr_agent = ManagerRecommendationAgent()
        step4_res = mgr_agent.run(
            extraction_findings=step1_findings,
            policy_findings=step2_findings,
            fraud_findings=step3_findings,
            risk_score=risk_score,
            violations_count=len(violations),
            duplicates_count=len(duplicates)
        )
        step4_status = step4_res["status"]
        step4_findings = step4_res["findings"]
        recommendation = step4_res["recommendation"]

        # Map recommendation to expense status: Approve -> Approved, Reject -> Rejected, Review -> Review
        status_map = {
            "Approve": "Approved",
            "Reject": "Rejected",
            "Review": "Review"
        }
        new_status = status_map.get(recommendation, "Review")
        
        cursor.execute("UPDATE Expenses SET status = ?, updated_at = ? WHERE id = ?", (new_status, now_str, expense_id))
        
        cursor.execute("""
            INSERT INTO AgentResults (expense_id, agent_name, status, findings, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (expense_id, mgr_agent.name, step4_status, json.dumps({
            "findings": step4_findings,
            "recommendation": recommendation
        }), now_str))
        conn.commit()

        # STEP 5: Create Audit Log
        audit_details = (
            f"Multi-agent audit completed. Recommendation: {recommendation}. "
            f"Risk Score: {risk_score}/100. Violations count: {len(violations)}. Duplicates count: {len(duplicates)}."
        )
        cursor.execute("""
            INSERT INTO AuditLogs (user_id, action, target_table, target_id, details, timestamp, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (None, "EXECUTE_AUDIT", "Expenses", expense_id, audit_details, now_str, "127.0.0.1"))
        conn.commit()

        return {
            "status": "success",
            "expense_id": expense_id,
            "recommendation": recommendation,
            "risk_score": risk_score,
            "violations_count": len(violations),
            "duplicates_count": len(duplicates),
            "findings": findings_log
        }

    except Exception as e:
        logger.error(f"Error in multi-agent workflow for expense {expense_id}: {str(e)}")
        conn.rollback()
        raise e
    finally:
        conn.close()
