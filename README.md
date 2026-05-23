# 🩺 GitDoctor & SmartCommit MCP Server

An advanced, privacy-focused, 100% local **Model Context Protocol (MCP)** server that transforms your AI agents into active repository diagnostics engineers and conventional commit supervisors.

Designed for developers utilizing Cursor, Claude Desktop, or other MCP-compatible IDEs, **GitDoctor** hooks directly into your local git environments to enforce clean code, generate semantic commits, and manage local branch debt cleanly and securely.

---

## 🏗️ Architecture & Interaction Flow

GitDoctor runs as a local stdio background service. The host application (e.g., Claude Desktop) executes the server in a sandboxed subprocess and passes execution instructions over standard input/output using structured JSON-RPC messages.

```mermaid
graph TD
    A[Claude Desktop / Cursor] <-->|JSON-RPC 2.0 over stdio| B[GitDoctor MCP Server]
    B <-->|Secure Subprocess wrapper| C[Local Git Repository]
    B <-->|Abstract Syntax Tree Parsing| D[Python Source Code Files]
    B -->|Dynamic Resource streams| E[Live Staged/Unstaged Diffs]
```

---

## ✨ Core Features

### 1. 🔍 Smart pre-flight code hygiene (`git_preflight_diagnostics`)
Scan modified code blocks line-by-line before writing a commit to catch:
* **AST Validation:** Compiles Python files dynamically through Abstract Syntax Trees to ensure no syntax/parsing errors slip into your history.
* **Left-Over Debug Prints:** Identifies temporary development logs like Python `print()`, `breakpoint()`, `import pdb`, and Javascript `console.log()` or `debugger;` calls.
* **Hardcoded Credentials:** Scans changed code via strict regex patterns for AWS Access Keys, Stripe API keys, Slack tokens, and common hardcoded variable secrets.
* **Reminder Tracking:** Maps outstanding `TODO` or `FIXME` items, reporting exact line contexts.
* **Commit-Accident Safeguards:** Warns if extremely large files (>5MB) are modified but missing from `.gitignore`.

### 2. 📝 Visual Code Change Analysis (`git_analyze_diff`)
Returns structured reports highlighting working-tree changes, line insertion/deletion statistics, and categorized lists of staged, unstaged, and untracked files. Excellent for fueling high-quality, descriptive AI commits.

### 3. 🚀 Conventional Smart Committer (`git_create_commit`)
Enables the AI agent to draft and execute Conventional Commit messages (e.g., `feat(api): add auth endpoint`) instantly. Built with protective layers: refuses to execute if the working tree is clean or if nothing is staged (unless explicit `stage_all` is requested).

### 4. 🧹 Stale Branch Pruning (`git_branch_health` & `git_prune_branch`)
Evaluates local branch health to clean up development clutter. 
* Categorizes branches as **Active** (committed within 14 days), **Stale** (inactive > 14 days and unmerged), or **Merged** (safely integrated into trunk).
* Allows safe interactive deletion (`git_prune_branch`) and refuses to delete your currently active checked-out branch.

---

## 🛠️ Installation & Setup

### Prerequisites
* macOS (M1/M2/M3 Architecture)
* Python 3.10+ installed
* Git CLI installed and configured

### 1. Clone & Setup Virtual Environment
Create a virtual environment inside your local directory and install the lightweight dependencies:

```bash
# Navigate to the workspace subfolder
cd git_doctor_mcp

# Create a local .venv (if not inherited from parent)
python3 -m venv .venv
source .venv/bin/activate

# Install requirements
pip install -r requirements.txt
```

---

## ⚙️ Host Configuration Guide

Register GitDoctor with your host application using the exact configurations below.

### 1. Claude Desktop Integration
Add the server config block to your local configuration file.
* **macOS Path:** `~/Library/Application Support/Claude/claude_desktop_config.json`

```json
{
  "mcpServers": {
    "git-doctor": {
      "command": "/Users/raza/Desktop/learn-agent-mcp/idk-mcp/.venv/bin/python",
      "args": [
        "/Users/raza/Desktop/learn-agent-mcp/git_doctor_mcp/server.py"
      ]
    }
  }
}
```

> [!NOTE]
> Make sure to replace the python command path and script path with your absolute local file system targets.

### 2. Cursor Settings Integration
1. Open Cursor and navigate to **Settings** (`Cmd + ,`) -> **Features** -> **MCP**.
2. Click **+ Add New MCP Server**.
3. Fill in the parameters:
   * **Name:** `git-doctor`
   * **Type:** `stdio`
   * **Command:** `/Users/raza/Desktop/learn-agent-mcp/idk-mcp/.venv/bin/python /Users/raza/Desktop/learn-agent-mcp/git_doctor_mcp/server.py`
4. Click **Save**.

---

## 🔬 Protocol Diagnostics & Testing

We have built a premium, standalone JSON-RPC 2.0 stdio client (`test_client.py`) to verify protocol conformity outside Cursor or Claude Desktop. It spawns the server, completes the initialize handshake, lists tools, executes diagnostics, and terminates the subprocess cleanly.

To run the automated verification suite:

```bash
# Run the test client inside your virtual environment
python3 test_client.py
```

### Protocol Payload Example (Preflight Check)
When the debugger executes `git_preflight_diagnostics` against files with issues, you will see raw JSON-RPC traffic on your screen:

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "result": {
    "structuredContent": {
      "status": "error",
      "scanned_files_count": 3,
      "issues_count": 3,
      "issues": [
        {
          "file": "test_warn.py",
          "line": 12,
          "severity": "error",
          "type": "SyntaxError",
          "message": "Compilation failed: '(' was never closed"
        },
        {
          "file": "test_warn.py",
          "line": 5,
          "severity": "warning",
          "type": "DebugLeftover",
          "message": "Active print() call (check if leftover debug)"
        }
      ]
    }
  }
}
```

---

## 🔒 Security & Privacy Guarantees
* **100% Offline operation:** No telemetry or source code snippets are sent to external parsing servers. 
* **Safe Subprocesses:** System commands are structured as explicit string arrays (`shell=False`) in `subprocess.run()`, completely eliminating shell command-injection attacks.
* **No Destructive Accidental Executions:** Destructive branch actions are protected by strict confirmation steps (`force=False` flags).
