import os
import sys
import threading
import time

# Ensure expense_audit_ai directory is in sys.path and set as working directory
pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "expense_audit_ai")
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

os.chdir(pkg_dir)

from main import start_backend_app, init_db, start_mcp_server

if __name__ == "__main__":
    print("="*70)
    print("        ENTERPRISE EXPENSE AUDIT AI AGENT - RENDER LAUNCHER")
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
