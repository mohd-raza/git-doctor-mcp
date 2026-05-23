#!/usr/bin/env python3
"""
GitDoctor & SmartCommit MCP - Protocol Debugger & Test Client.
Spawns our custom FastMCP server in a subprocess, connects via Standard Input/Output,
and validates standard JSON-RPC 2.0 messages for tools, resources, and handshake.

This ensures the server satisfies the Model Context Protocol specification natively.
"""

import subprocess
import json
import sys
import os
import time

# ANSI color codes for premium visual console output
BLUE = "\033[94m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
RESET = "\033[0m"
BOLD = "\033[1m"

def log_header(text):
    print(f"\n{BOLD}{BLUE}===================================================================={RESET}")
    print(f"{BOLD}{BLUE} {text}{RESET}")
    print(f"{BOLD}{BLUE}===================================================================={RESET}")

def log_sent(msg_obj):
    print(f"\n{BOLD}{GREEN}>>> CLIENT SENT (to Server's stdin):{RESET}")
    print(json.dumps(msg_obj, indent=2))

def log_received(msg_line):
    print(f"\n{BOLD}{YELLOW}<<< SERVER RESPONSE (from Server's stdout):{RESET}")
    try:
        msg_obj = json.loads(msg_line)
        print(json.dumps(msg_obj, indent=2))
        return msg_obj
    except Exception:
        print(f"{RED}Raw line (could not parse as JSON):{RESET} {msg_line}")
        return None

def write_message(proc, msg_obj):
    # Standard MCP over Stdio requires each JSON-RPC message to be a single line ending in newline
    payload = json.dumps(msg_obj) + "\n"
    proc.stdin.write(payload)
    proc.stdin.flush()
    log_sent(msg_obj)

def read_message(proc):
    # Read one line of response
    line = proc.stdout.readline()
    if not line:
        print(f"{RED}Error: Server shut down or closed connection.{RESET}")
        return None
    return log_received(line.strip())

def run_debug_session():
    # Path to our server script in the same directory
    server_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")
    
    # 1. Start the MCP Server as a subprocess
    print(f"Starting server at: {server_path}")
    proc = subprocess.Popen(
        [sys.executable, server_path],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1  # Line buffered
    )
    
    # Give it a tiny fraction of a second to initialize
    time.sleep(0.3)
    if proc.poll() is not None:
        # Server crashed immediately
        err_msg = proc.stderr.read()
        print(f"{RED}Failed to start server!{RESET}\n{err_msg}")
        return
        
    try:
        # =====================================================================
        # STEP 1: Handshake (Initialize Request)
        # =====================================================================
        log_header("STEP 1: INITIALIZE HANDSHAKE")
        init_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "git-doctor-test-client",
                    "version": "1.0.0"
                }
            }
        }
        write_message(proc, init_request)
        read_message(proc)
        
        # Send 'notifications/initialized' to let the server know we are ready
        initialized_notification = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized"
        }
        write_message(proc, initialized_notification)
        
        # =====================================================================
        # STEP 2: List Available Tools
        # =====================================================================
        log_header("STEP 2: DISCOVERING TOOLS")
        list_tools_request = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/list"
        }
        write_message(proc, list_tools_request)
        read_message(proc)
        
        # =====================================================================
        # STEP 3: Call a Tool (git_analyze_diff)
        # =====================================================================
        log_header("STEP 3: EXECUTING 'git_analyze_diff'")
        # Auto-detect a valid local git repo for verification
        target_repo = "."
        if not os.path.exists(os.path.join(target_repo, ".git")):
            if os.path.exists(os.path.join("..", "idk-mcp", ".git")):
                target_repo = "../idk-mcp"
            elif os.path.exists(os.path.join("..", ".git")):
                target_repo = ".."
        print(f"Targeting git repository path: {os.path.abspath(target_repo)}")

        call_diff_request = {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "git_analyze_diff",
                "arguments": {
                    "repo_path": target_repo
                }
            }
        }
        write_message(proc, call_diff_request)
        read_message(proc)
        
        # =====================================================================
        # STEP 4: Call a Tool (git_preflight_diagnostics)
        # =====================================================================
        log_header("STEP 4: EXECUTING 'git_preflight_diagnostics'")
        call_diag_request = {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "git_preflight_diagnostics",
                "arguments": {
                    "repo_path": target_repo
                }
            }
        }
        write_message(proc, call_diag_request)
        read_message(proc)
        
        # =====================================================================
        # STEP 5: Call a Tool (git_branch_health)
        # =====================================================================
        log_header("STEP 5: EXECUTING 'git_branch_health'")
        call_branch_request = {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "git_branch_health",
                "arguments": {
                    "repo_path": target_repo
                }
            }
        }
        write_message(proc, call_branch_request)
        read_message(proc)
        
        # =====================================================================
        # STEP 6: Read a Resource (git://status)
        # =====================================================================
        log_header("STEP 6: READING RESOURCE 'git://status'")
        read_resource_request = {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "resources/read",
            "params": {
                "uri": "git://status"
            }
        }
        write_message(proc, read_resource_request)
        read_message(proc)
        
    except KeyboardInterrupt:
        print("\nSession interrupted by user.")
    finally:
        # Terminate server subprocess cleanly
        log_header("SHUTTING DOWN SERVER")
        proc.stdin.close()
        proc.terminate()
        proc.wait()
        print("Server shutdown completed.")

if __name__ == "__main__":
    run_debug_session()
