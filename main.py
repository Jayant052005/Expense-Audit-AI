import os
import sys

# Ensure inner directory is in Python path
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "expense_audit_ai"))

from expense_audit_ai.main import start_backend_app, start_mcp_server, init_db
import threading
import time

if __name__ == "__main__":
    print("[SYSTEM] Starting Enterprise Expense Audit application via root entrypoint...")
    try:
        init_db()
    except Exception as e:
        print(f"[WARNING] Database initialization note: {e}")

    # Spawn local MCP server thread
    mcp_thread = threading.Thread(target=start_mcp_server, daemon=True)
    mcp_thread.start()
    time.sleep(1)

    # Start main FastAPI backend application
    start_backend_app()
