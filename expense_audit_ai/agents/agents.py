import os
import sys
import json
import requests
import logging
from typing import Dict, Any, List, Optional

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logger = logging.getLogger("expense_audit_agents")
logging.basicConfig(level=logging.INFO)

MCP_URL = "http://127.0.0.1:8001/mcp/execute"
OLLAMA_URL = "http://127.0.0.1:11434/api/generate"

def call_mcp_tool(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Helper to route tool calls via the local MCP server over HTTP JSON-RPC."""
    payload = {
        "jsonrpc": "2.0",
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments
        },
        "id": 1
    }
    try:
        response = requests.post(MCP_URL, json=payload, timeout=5.0)
        response.raise_for_status()
        resp_json = response.json()
        if "error" in resp_json:
            raise ValueError(resp_json["error"]["message"])
        return resp_json.get("result", {})
    except Exception as e:
        logger.warning(f"MCP Tool call to '{tool_name}' failed: {e}. Executing direct local fallback.")
        # Re-raise to let the caller handle it or execute locally
        raise e

def call_ollama(prompt: str, system_prompt: str = "") -> str:
    """Helper to query local Ollama server. Raises Exception if unavailable."""
    payload = {
        "model": "llama3",
        "prompt": prompt,
        "system": system_prompt,
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=3.0)
    response.raise_for_status()
    return response.json().get("response", "")

class ReceiptExtractionAgent:
    def __init__(self):
        self.name = "Receipt Extraction Agent"

    def run(self, file_path: str) -> Dict[str, Any]:
        logger.info(f"[{self.name}] Started processing receipt at {file_path}")
        
        # 1. Fetch parser results from MCP
        try:
            mcp_res = call_mcp_tool("receipt_parser_tool", {"file_path": file_path})
            extracted_data = mcp_res["extracted_data"]
            masked_data = mcp_res["masked_data"]
            file_hash = mcp_res["file_hash"]
        except Exception:
            # Fallback if MCP server is offline
            from mcp_server.server import run_receipt_parser_tool
            res = run_receipt_parser_tool(file_path)
            extracted_data = res["extracted_data"]
            masked_data = res["masked_data"]
            file_hash = res["file_hash"]

        # 2. Reasoning (Try Ollama, fallback to Heuristics)
        findings = ""
        ollama_active = False
        try:
            prompt = f"""
            Analyze this extracted receipt metadata and raw text.
            Metadata: {json.dumps(masked_data)}
            Write a detailed audit extraction summary. Confirm if any personal data, emails, or credit card digits were masked, and state if the category fits the merchant.
            """
            findings = call_ollama(prompt, "You are an AI receipt auditor assistant.")
            ollama_active = True
        except Exception:
            logger.info("Ollama unavailable. Utilizing Agent local extraction heuristics.")
            # Heuristic Agent findings text
            masked_text = masked_data.get("masked_text", "")
            cc_masked = "[CARD MASKED]" in masked_text
            email_masked = "[EMAIL MASKED]" in masked_text
            phone_masked = "[PHONE MASKED]" in masked_text
            
            mask_notes = []
            if cc_masked: mask_notes.append("credit card digits")
            if email_masked: mask_notes.append("contact email")
            if phone_masked: mask_notes.append("phone numbers")
            
            mask_summary = f"Masked sensitive identifiers: {', '.join(mask_notes)}." if mask_notes else "No sensitive PII identifiers detected for masking."
            
            findings = (
                f"Receipt successfully processed. Extracted Merchant: '{extracted_data['merchant']}', "
                f"Date: '{extracted_data['date']}', Amount: ${extracted_data['amount']:.2f}, Tax: ${extracted_data['tax']:.2f}. "
                f"Category classified as '{extracted_data['category']}'. {mask_summary} "
                f"Information verified and structured for corporate compliance check."
            )

        return {
            "agent_name": self.name,
            "status": "Passed",
            "file_hash": file_hash,
            "extracted_data": extracted_data,
            "masked_data": masked_data,
            "findings": findings,
            "llm_reasoning": ollama_active
        }

class ExpensePolicyAgent:
    def __init__(self):
        self.name = "Expense Policy Agent"

    def run(self, category: str, amount: float, date: str) -> Dict[str, Any]:
        amount = float(amount)
        logger.info(f"[{self.name}] Running compliance checks for category={category}, amount={amount:.2f}")

        # 1. Fetch policy checker results from MCP
        try:
            mcp_res = call_mcp_tool("policy_checker_tool", {
                "category": category,
                "amount": amount,
                "date": date
            })
            violations = mcp_res["violations"]
            status = mcp_res["status"]
        except Exception:
            # Fallback if MCP server offline
            from mcp_server.server import run_policy_checker_tool
            res = run_policy_checker_tool(category, amount, date)
            violations = res["violations"]
            status = res["status"]

        # 2. Reasoning (Try Ollama, fallback to Heuristics)
        findings = ""
        ollama_active = False
        try:
            prompt = f"""
            Analyze these policy violations found for a {category} expense of ${amount:.2f} on {date}.
            Violations list: {json.dumps(violations)}
            Write a detailed auditor policy evaluation summary explaining if the claim violates rules and why.
            """
            findings = call_ollama(prompt, "You are an expert corporate policy auditor.")
            ollama_active = True
        except Exception:
            logger.info("Ollama unavailable. Utilizing Agent compliance checker heuristics.")
            if violations:
                explanations = [v["explanation"] for v in violations]
                findings = f"Compliance Check: FAILED. Found {len(violations)} policy violation(s). " + " ".join(explanations)
            else:
                findings = f"Compliance Check: PASSED. Expense of ${amount:.2f} for '{category}' falls within allowable limits. No policy flags triggered."

        return {
            "agent_name": self.name,
            "status": "Passed" if status == "success" else "Failed",
            "violations": violations,
            "findings": findings,
            "llm_reasoning": ollama_active
        }

class FraudDetectionAgent:
    def __init__(self):
        self.name = "Fraud Detection Agent"

    def run(self, file_hash: str, merchant: str, date: str, amount: float, violations: List[Dict[str, Any]], expense_id: Optional[int] = None) -> Dict[str, Any]:
        amount = float(amount)
        logger.info(f"[{self.name}] Investigating fraud risks for merchant={merchant}, amount={amount:.2f}")

        # 1. Fetch duplicates from MCP
        try:
            mcp_dup = call_mcp_tool("duplicate_receipt_checker_tool", {
                "file_hash": file_hash,
                "merchant": merchant,
                "date": date,
                "amount": amount,
                "expense_id": expense_id
            })
            duplicates = mcp_dup["duplicates"]
            is_duplicate = mcp_dup["status"] == "flagged"
        except Exception:
            # Fallback
            from mcp_server.server import run_duplicate_receipt_checker_tool
            res = run_duplicate_receipt_checker_tool(file_hash, merchant, date, amount, expense_id)
            duplicates = res["duplicates"]
            is_duplicate = res["status"] == "flagged"

        # 2. Fetch risk score from MCP
        try:
            mcp_risk = call_mcp_tool("risk_scoring_tool", {
                "amount": amount,
                "violations": violations,
                "duplicates": duplicates,
                "merchant": merchant,
                "date": date
            })
            risk_score = mcp_risk["risk_score"]
            risk_level = mcp_risk["risk_level"]
            factors = mcp_risk["factors"]
        except Exception:
            # Fallback
            from mcp_server.server import run_risk_scoring_tool
            res = run_risk_scoring_tool(amount, violations, duplicates, merchant, date)
            risk_score = res["risk_score"]
            risk_level = res["risk_level"]
            factors = res["factors"]

        # 3. Reasoning (Try Ollama, fallback to Heuristics)
        findings = ""
        ollama_active = False
        try:
            prompt = f"""
            Analyze these fraud risk indicators.
            Risk Score: {risk_score}/100 ({risk_level})
            Duplicate matches: {json.dumps(duplicates)}
            Risk Factors: {json.dumps(factors)}
            Write a detailed fraud investigator analysis summary outlining the risk score and suspicious indicators.
            """
            findings = call_ollama(prompt, "You are a senior corporate forensic auditor specializing in expense fraud detection.")
            ollama_active = True
        except Exception:
            logger.info("Ollama unavailable. Utilizing Agent fraud heuristics.")
            if risk_score >= 70:
                findings = (
                    f"Fraud Analysis: HIGH RISK ({risk_score}/100). "
                    f"Significant audit indicators triggered. Risk Factors: {', '.join(factors)}. "
                    f"Action Required: High risk threshold met. Claims with exact duplicates or policy overruns "
                    f"require formal auditor inquiry and receipts authentication."
                )
            elif risk_score >= 35:
                findings = (
                    f"Fraud Analysis: MEDIUM RISK ({risk_score}/100). "
                    f"Minor indicators identified. Factors: {', '.join(factors)}. "
                    f"Audit recommendation: Verify manual receipt details."
                )
            else:
                findings = (
                    f"Fraud Analysis: LOW RISK ({risk_score}/100). "
                    f"No duplicate files detected. Transaction amount and temporal parameters are normal. "
                    f"No indicators of fraud or altered receipt parameters."
                )

        return {
            "agent_name": self.name,
            "status": "Passed" if risk_score < 70 else "Flagged",
            "risk_score": risk_score,
            "risk_level": risk_level,
            "duplicates": duplicates,
            "findings": findings,
            "llm_reasoning": ollama_active
        }

class ManagerRecommendationAgent:
    def __init__(self):
        self.name = "Manager Recommendation Agent"

    def run(self, extraction_findings: str, policy_findings: str, fraud_findings: str, risk_score: int, violations_count: int, duplicates_count: int) -> Dict[str, Any]:
        risk_score = int(risk_score)
        violations_count = int(violations_count)
        duplicates_count = int(duplicates_count)
        logger.info(f"[{self.name}] Formulating final manager recommendation. Risk Score={risk_score}")

        # Determine recommendation category
        recommendation = "Approve"
        if risk_score >= 70 or duplicates_count > 0:
            recommendation = "Reject"
        elif risk_score >= 35 or violations_count > 0:
            recommendation = "Review"

        # Reasoning (Try Ollama, fallback to Heuristics)
        findings = ""
        ollama_active = False
        try:
            prompt = f"""
            Summarize findings from auditing agents:
            - Extraction details: {extraction_findings}
            - Policy details: {policy_findings}
            - Fraud details: {fraud_findings}
            
            Determine final decision recommendation: {recommendation} (Risk Score: {risk_score}/100).
            Write a professional executive summary for managers recommending Approve, Reject, or Review, including the key justifications.
            """
            findings = call_ollama(prompt, "You are a professional managerial advisor recommending expense approvals.")
            ollama_active = True
        except Exception:
            logger.info("Ollama unavailable. Utilizing Agent summarizer heuristics.")
            if recommendation == "Reject":
                findings = (
                    f"Recommendation: REJECT. "
                    f"Justification: The expense audit has flagged this submission due to high risk profile "
                    f"(Score: {risk_score}/100) and/or duplicate claim detection. Details: {policy_findings} {fraud_findings}"
                )
            elif recommendation == "Review":
                findings = (
                    f"Recommendation: REVIEW. "
                    f"Justification: Submission has been routed for manual manager/auditor inspection. "
                    f"The claim exceeds company expense limits or has minor risk indicators (Risk Score: {risk_score}/100). "
                    f"Details: {policy_findings}"
                )
            else:
                findings = (
                    f"Recommendation: APPROVE. "
                    f"Justification: Standard claims check passed. Expense conforms fully to active company policy, "
                    f"exhibiting low-risk characteristics (Risk Score: {risk_score}/100). Ready for automated reimbursement."
                )

        return {
            "agent_name": self.name,
            "status": "Passed" if recommendation != "Reject" else "Failed",
            "recommendation": recommendation,
            "findings": findings,
            "llm_reasoning": ollama_active
        }
