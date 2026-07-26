import os
import sys
import time
import threading
import uvicorn

# Ensure the root of the project is in the Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database.db_manager import init_db

def start_mcp_server():
    """Starts the local Model Context Protocol (MCP) server on port 8001."""
    print("[SYSTEM] Starting local Model Context Protocol (MCP) server on port 8001...")
    uvicorn.run("mcp_server.server:app", host="127.0.0.1", port=8001, log_level="warning")

def start_backend_app():
    """Starts the main corporate dashboard FastAPI application on port 5000 (or PORT env var)."""
    port = int(os.environ.get("PORT", 5000))
    print(f"[SYSTEM] Starting Enterprise Expense Audit main dashboard on port {port}...")
    uvicorn.run("backend.app:app", host="0.0.0.0", port=port, log_level="info")

if __name__ == "__main__":
    print("="*70)
    print("        ENTERPRISE EXPENSE AUDIT AI AGENT - SERVICE LAUNCHER")
    print("="*70)
    
    # 1. Initialize SQLite Database
    print("[SYSTEM] Verifying SQLite database initialization...")
    try:
        init_db()
        print("[SYSTEM] Database verification complete.")
    except Exception as e:
        print(f"[ERROR] Database initialization failed: {e}", file=sys.stderr)
        sys.exit(1)
        
    # 2. Spawn local MCP server thread
    mcp_thread = threading.Thread(target=start_mcp_server, daemon=True)
    mcp_thread.start()
    
    # Give the MCP server a moment to bind to socket
    time.sleep(1.5)
    
    # 3. Spawn primary dashboard FastAPI app
    try:
        start_backend_app()
    except KeyboardInterrupt:
        print("\n[SYSTEM] Services terminated by user request. Exiting clean.")
