# Enterprise Expense Audit AI Agent

An enterprise-grade, multi-agent AI system designed for final-year capstone projects and portfolio showcases. This system automates the audit, verification, and risk assessment of corporate expense claims by combining a local Model Context Protocol (MCP) server, SQLite database, Role-Based Access Control (RBAC), and sequential AI Agents.

---

## 🛠️ System Architecture

```
                               ┌────────────────────────────────┐
                               │     Web Dashboard (Frontend)   │
                               └──────────────┬─────────────────┘
                                              │ REST / JSON-RPC
                                              ▼
                               ┌────────────────────────────────┐
                               │         FastAPI Backend        │
                               └──────┬──────────────────┬──────┘
                                      │                  │
                                      ▼                  ▼
                         ┌────────────┴───┐     ┌────────┴──────────┐
                         │ SQLite Database│     │ Local MCP Server  │
                         └────────────────┘     └────────┬──────────┘
                                                         │ JSON-RPC (HTTP)
                                                         ▼
                                                ┌────────┴──────────┐
                                                │  Agent Workflow   │
                                                └───────────────────┘
```

The system is split into two primary components that communicate exclusively through standardized tool definitions:
1. **Local Model Context Protocol (MCP) Server**: Runs on port `8001`, exposing core computational tools (`receipt_parser_tool`, `policy_checker_tool`, `duplicate_receipt_checker_tool`, `risk_scoring_tool`, `audit_log_tool`) over JSON-RPC.
2. **AI Agent Orchestrator**: Executes a pipeline of sequential agents who query the MCP tools to perform OCR, compliance checking, forensic fraud analytics, and compile manager-ready recommendations.

### The Multi-Agent Pipeline
* **Receipt Extraction Agent**: Triggers OCR parsing of PDFs/images. Validates parameters and masks sensitive PII (credit cards, emails, phone numbers).
* **Expense Policy Agent**: Checks extracted parameters against active DB limit policies (e.g., $50 daily limit for food, $250 for hotels) and weekend submission rules.
* **Fraud Detection Agent**: Computes files SHA-256 hashes to identify duplicate receipts. Detects round-number claim anomalies and outputs a risk score from `0` to `100`.
* **Manager Recommendation Agent**: Consolidates audits into an executive summary, recommending `Approve`, `Reject`, or `Review` based on risk levels.

---

## 🔒 Enterprise Security & RBAC

The system implements Role-Based Access Control (RBAC) powered by cryptographically signed JWT session authorization:
* **Employee**: Can submit expenses (dropzone upload + manual details), review their historical claims list, and inspect individual audit records.
* **Manager**: Can view all company submissions, read AI agents' reasoning reports, and manually override approval/rejection states.
* **Auditor**: Full access to the Audit Queue, details of agent OCR inputs, risk scoring logs, and audit logs.
* **Administrator**: Full organizational access. Able to edit user roles, adjust active category policy limits, and review the live scrolling system operations audit trail.

---

## 📂 Project Structure

```
expense_audit_ai/
│
├── database/
│   ├── db_manager.py     # SQLite manager, table schemas, and database seeder
│   └── expense_audit.db   # Generated SQLite database file
│
├── mcp_server/
│   └── server.py         # local MCP JSON-RPC Server exposing the 5 audit tools
│
├── backend/
│   ├── auth.py           # JWT token handler and role verification decorators
│   └── app.py            # FastAPI main router endpoints and static files server
│
├── agents/
│   ├── agents.py         # 4 AI Agents with Ollama connections & local fallback
│   └── workflow.py       # Workflow orchestrator chaining agent sequences
│
├── templates/
│   └── index.html        # Glassmorphic single page dashboard (SPA)
│
├── static/
│   └── css/styles.css    # Premium CSS (neon accent badges, animations, layout)
│   └── js/app.js         # Frontend controller (fetches, charts, detailed modals)
│
├── uploads/              # Storage directory for uploaded receipt files
│
├── main.py               # Main launcher (checks DB, spawns MCP thread, runs FastAPI)
├── requirements.txt      # List of project python dependencies
└── README.md             # This file
```

---

## ⚡ Setup & Installation

### 1. Prerequisite Dependencies
Ensure you have Python 3.10+ (Fully compatible with Python 3.14+) installed.
Install the backend dependencies:
```bash
pip install -r requirements.txt
```

### 2. (Optional) Ollama Local LLM
The agents support local Llama 3 inference. If you have Ollama installed:
1. Download Llama 3 model:
   ```bash
   ollama pull llama3
   ```
2. Make sure Ollama service is running on its default port: `http://localhost:11434`.
*If Ollama is not active, the system automatically engages its high-fidelity local extraction and reasoning fallback engine, allowing the app to run smoothly out-of-the-box in any developer environment.*

---

## 🚀 Running the Project

Launch both the MCP tool host and the FastAPI dashboard app in a single command:
```bash
python main.py
```

Open your browser and navigate to:
👉 **[http://127.0.0.1:5000](http://127.0.0.1:5000)**

---

## 🔑 Demo Account Credentials

Use these seeded logins to test individual roles. All accounts use password: `password123`

| Username | Role | Authorization Access |
| :--- | :--- | :--- |
| **`employee1`** | Employee | Upload receipt, submit claim, inspect own details. |
| **`manager1`** | Manager | Review all claims, execute manual Approve/Reject overrides. |
| **`auditor1`** | Auditor | System audit queue dashboard, check OCR details, review risk scores. |
| **`admin1`** | Administrator | Edit policies, update user roles, view live audit logs ledger. |

---

## 🧪 Testing Scenarios

1. **Submit Standard Compliant Expense**:
   Log in as `employee1`. Go to **File Expense**. Upload a coffee receipt or enter manual details (Merchant: Starbucks, Category: Food, Amount: 18.50). Submit claim. You'll see a pop-up modal showing risk score `12/100` (Low), passing extraction checks, and recommended for auto-approval.
2. **Submit Policy Violating Expense**:
   As `employee1`, submit a travel claim with amount `650.00` (violating Travel policy limit $500). The Policy agent flags the violation, the Fraud agent increases the risk score to `85/100`, and the Manager agent recommends rejection.
3. **Verify Manager Override**:
   Log in as `manager1`. Go to **Audit Queue**, click **Review Audit** on the violating $650 travel claim, inspect the agent timeline node reasoning details, and click **Approve Reimbursement** or **Request Review** to manually override.
4. **Modify Active Corporate Limits**:
   Log in as `admin1`. Go to **Admin Control**, click **Create Limit Rule** or edit the existing `Food` limit from $50.00 to $10.00. Log back in as `employee1`, submit a $25 food claim, and verify that the Policy Agent immediately flags the breach.
5. **Inspect Operations Trail**:
   As `admin1` or `auditor1`, inspect the **Live Audit Logs** panel under the Admin Control tab. You will see timestamps, actions (e.g. `USER_LOGIN`, `SUBMIT_EXPENSE`, `EXECUTE_AUDIT`, `APPROVE_EXPENSE`), affected items, and actor usernames.
