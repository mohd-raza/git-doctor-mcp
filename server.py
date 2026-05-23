#!/usr/bin/env python3
"""
GitDoctor & SmartCommit MCP Server.
Provides tools and resources to perform pre-flight checks, conventional commits,
and repository spring-cleaning safely and efficiently.
"""

import os
import sys
import subprocess
import ast
import re
import datetime
from typing import Dict, Any, List, Tuple
from fastmcp import FastMCP

# Initialize FastMCP server
mcp = FastMCP("git-doctor")

# =====================================================================
# GIT SUBPROCESS HELPERS (Execution Safety)
# =====================================================================

def run_git_command(args: List[str], repo_path: str = ".") -> Tuple[str, str, int]:
    """
    Executes a Git CLI command safely using subprocess.run without a shell wrapper
    to prevent command injection.
    
    Returns:
        (stdout, stderr, exit_code)
    """
    # Resolve absolute path for safety
    abs_repo_path = os.path.abspath(repo_path)
    
    # Ensure git is installed and directory exists
    if not os.path.isdir(abs_repo_path):
        return "", f"Directory does not exist: {abs_repo_path}", 1
        
    try:
        result = subprocess.run(
            ["git"] + args,
            cwd=abs_repo_path,
            capture_output=True,
            text=True,
            check=False
        )
        return result.stdout, result.stderr, result.returncode
    except FileNotFoundError:
        return "", "Git executable not found. Make sure git is installed and in your PATH.", 127
    except Exception as e:
        return "", f"Unexpected error executing git: {str(e)}", 1


def is_git_repo(repo_path: str = ".") -> bool:
    """Verifies if the target directory is a valid git repository."""
    _, _, code = run_git_command(["rev-parse", "--is-inside-work-tree"], repo_path)
    return code == 0


# =====================================================================
# 1. TOOLS (Executable Actions)
# =====================================================================

@mcp.tool()
def git_analyze_diff(repo_path: str = ".") -> str:
    """
    Analyzes staged and unstaged code changes in the repository.
    Returns a structured summary highlighting file counts, line stats,
    and a file-by-file impact report. Use this to prepare elegant commits.
    
    Parameters:
    - repo_path: Absolute or relative path to the git repository (default '.').
    """
    if not is_git_repo(repo_path):
        return "Error: Target directory is not a Git repository."
        
    # Get high-level changes
    status_out, _, _ = run_git_command(["status", "--porcelain"], repo_path)
    if not status_out.strip():
        return "No changes detected in the working tree. Your repository is clean."
        
    # Get changes statistics
    stat_unstaged_out, _, _ = run_git_command(["diff", "--stat"], repo_path)
    stat_staged_out, _, _ = run_git_command(["diff", "--cached", "--stat"], repo_path)
    
    # Collect files categorized
    staged_files = []
    unstaged_files = []
    untracked_files = []
    
    for line in status_out.splitlines():
        if len(line) < 3:
            continue
        status_code = line[:2]
        filepath = line[3:]
        
        # Staged status: X column
        if status_code[0] in ("M", "A", "D", "R"):
            staged_files.append(f"  {status_code[0]} {filepath}")
        # Unstaged status: Y column
        if status_code[1] in ("M", "D"):
            unstaged_files.append(f"  M {filepath}")
        elif status_code == "??":
            untracked_files.append(f"  ? {filepath}")
            
    summary = ["=== GIT WORKSPACE ANALYTICS ==="]
    
    if staged_files:
        summary.append("\n[STAGED FOR COMMIT]")
        summary.extend(staged_files)
        if stat_staged_out.strip():
            summary.append(stat_staged_out.strip())
            
    if unstaged_files:
        summary.append("\n[UNSTAGED CHANGES]")
        summary.extend(unstaged_files)
        if stat_unstaged_out.strip():
            summary.append(stat_unstaged_out.strip())
            
    if untracked_files:
        summary.append("\n[UNTRACKED FILES]")
        summary.extend(untracked_files[:10])
        if len(untracked_files) > 10:
            summary.append(f"  ... and {len(untracked_files) - 10} more untracked files.")
            
    return "\n".join(summary)


@mcp.tool()
def git_preflight_diagnostics(repo_path: str = ".") -> Dict[str, Any]:
    """
    Performs pre-commit code-hygiene checks on modified and staged files.
    Scans for Python syntax errors, forgotten debug prints/statements,
    plain-text secrets/credentials, and large files. Use this before committing.
    
    Parameters:
    - repo_path: Absolute or relative path to the git repository (default '.').
    """
    if not is_git_repo(repo_path):
        return {"status": "error", "error": "Target directory is not a Git repository."}
        
    status_out, _, _ = run_git_command(["status", "--porcelain"], repo_path)
    if not status_out.strip():
        return {"status": "clean", "message": "No modified files to check."}
        
    issues = []
    scanned_count = 0
    
    # Define regex patterns for suspicious secrets
    secret_patterns = [
        (re.compile(r"(?:api_key|apikey|secret|password|passwd|private_key|token)\s*=\s*['\"]([a-zA-Z0-9_\-\.\/]{12,})['\"]", re.IGNORECASE), "Possible hardcoded variable secret"),
        (re.compile(r"sk_live_[a-zA-Z0-9]{24}"), "Stripe Live Secret Key detected"),
        (re.compile(r"AKIA[A-Z0-9]{16}"), "AWS Access Key ID pattern detected"),
        (re.compile(r"xox[baprs]-[0-9]{10,12}"), "Slack API Token pattern detected")
    ]
    
    # Common debug statements
    debug_patterns = {
        ".py": [
            (re.compile(r"\bprint\s*\("), "Active print() call (check if leftover debug)"),
            (re.compile(r"\bbreakpoint\s*\("), "Active breakpoint() statement"),
            (re.compile(r"\bpdb\.set_trace\b"), "pdb debugger trace call"),
            (re.compile(r"\bimport\s+pdb\b"), "pdb import found")
        ],
        ".js": [
            (re.compile(r"\bconsole\.log\s*\("), "console.log() debug print"),
            (re.compile(r"\bdebugger\b"), "debugger; statement")
        ],
        ".ts": [
            (re.compile(r"\bconsole\.log\s*\("), "console.log() debug print"),
            (re.compile(r"\bdebugger\b"), "debugger; statement")
        ]
    }
    
    # Scan files
    for line in status_out.splitlines():
        if len(line) < 3:
            continue
        status_code = line[:2]
        filepath = line[3:].strip()
        
        # We check modified, added, renamed, unstaged files. Skip deleted.
        if "D" in status_code:
            continue
            
        abs_file_path = os.path.abspath(os.path.join(repo_path, filepath))
        if not os.path.isfile(abs_file_path):
            continue
            
        scanned_count += 1
        _, ext = os.path.splitext(filepath)
        ext = ext.lower()
        
        # 1. Size Check
        file_size = os.path.getsize(abs_file_path)
        if file_size > 5 * 1024 * 1024:  # 5MB
            issues.append({
                "file": filepath,
                "line": 0,
                "severity": "warning",
                "type": "LargeFile",
                "message": f"File is large ({file_size // (1024*1024)}MB). Ensure it is not committed by accident and should be in .gitignore."
            })
            
        # Limit scanner to code/text extension types to avoid scanning binaries
        if ext not in (".py", ".js", ".ts", ".html", ".css", ".json", ".md", ".sh", ".yaml", ".yml"):
            continue
            
        try:
            with open(abs_file_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception as e:
            issues.append({
                "file": filepath,
                "line": 0,
                "severity": "warning",
                "type": "ReadError",
                "message": f"Unable to read file for analysis: {str(e)}"
            })
            continue
            
        # 2. Syntax Validation (Python AST compilation)
        if ext == ".py":
            try:
                ast.parse(content, filename=filepath)
            except SyntaxError as e:
                issues.append({
                    "file": filepath,
                    "line": e.lineno or 0,
                    "severity": "error",
                    "type": "SyntaxError",
                    "message": f"Compilation failed: {e.msg}"
                })
                
        # 3. Line by Line Diagnostics
        lines = content.splitlines()
        for idx, line_content in enumerate(lines, 1):
            stripped_line = line_content.strip()
            
            # Skip comments to minimize false positives
            if stripped_line.startswith("#") or stripped_line.startswith("//") or stripped_line.startswith("/*"):
                continue
                
            # TODO / FIXME check (informational/warning status)
            if "TODO" in line_content or "FIXME" in line_content:
                issues.append({
                    "file": filepath,
                    "line": idx,
                    "severity": "info",
                    "type": "TodoFound",
                    "message": f"Unresolved reminder found: '{stripped_line[:40]}...'"
                })
                
            # Debug statements check
            if ext in debug_patterns:
                for pattern, desc in debug_patterns[ext]:
                    if pattern.search(line_content):
                        issues.append({
                            "file": filepath,
                            "line": idx,
                            "severity": "warning",
                            "type": "DebugLeftover",
                            "message": desc
                        })
                        
            # Secrets check
            for pattern, desc in secret_patterns:
                match = pattern.search(line_content)
                if match:
                    # Skip dummy test values
                    potential_val = match.group(1) if len(match.groups()) > 0 else match.group(0)
                    if any(dummy in potential_val.lower() for dummy in ("dummy", "test", "mock", "placeholder", "your_api")):
                        continue
                        
                    issues.append({
                        "file": filepath,
                        "line": idx,
                        "severity": "error",
                        "type": "HardcodedSecret",
                        "message": f"{desc} (starts with: '{potential_val[:8]}...')"
                    })
                    
    # Formulate status response
    has_errors = any(i["severity"] == "error" for i in issues)
    has_warnings = any(i["severity"] == "warning" for i in issues)
    
    status = "clean"
    if has_errors:
        status = "error"
    elif has_warnings:
        status = "warning"
        
    return {
        "status": status,
        "scanned_files_count": scanned_count,
        "issues_count": len(issues),
        "issues": issues
    }


@mcp.tool()
def git_create_commit(message: str, stage_all: bool = False, repo_path: str = ".") -> str:
    """
    Safely executes a git commit command.
    Stages all active changes first if 'stage_all' is True.
    Ensures that a commit is not accidentally made on an empty diff.
    
    Parameters:
    - message: The exact Conventional Commit message (e.g. 'feat(api): add auth endpoint').
    - stage_all: If True, executes 'git add -A' before committing (default False).
    - repo_path: Absolute or relative path to the git repository (default '.').
    """
    if not is_git_repo(repo_path):
        return "Error: Target directory is not a Git repository."
        
    if not message or not message.strip():
        return "Error: A non-empty commit message must be provided."
        
    # Stage files if requested
    if stage_all:
        _, err, code = run_git_command(["add", "-A"], repo_path)
        if code != 0:
            return f"Failed to stage files: {err}"
            
    # Check if anything is staged to commit
    status_out, _, _ = run_git_command(["status", "--porcelain"], repo_path)
    has_staged = False
    for line in status_out.splitlines():
        if len(line) >= 2 and line[0] in ("M", "A", "D", "R"):
            has_staged = True
            break
            
    if not has_staged:
        return "Error: Nothing is staged for commit. Stage changes first or set 'stage_all' to True."
        
    # Execute commit
    stdout, stderr, code = run_git_command(["commit", "-m", message], repo_path)
    if code == 0:
        return f"Commit succeeded!\n\n{stdout}"
    else:
        return f"Commit failed with exit code {code}.\nError details:\n{stderr}"


@mcp.tool()
def git_branch_health(repo_path: str = ".") -> Dict[str, Any]:
    """
    Analyzes local branches and evaluates repository health.
    Identifies active, stale, and already-merged branches to clean up git bloat.
    
    Parameters:
    - repo_path: Absolute or relative path to the git repository (default '.').
    """
    if not is_git_repo(repo_path):
        return {"status": "error", "error": "Target directory is not a Git repository."}
        
    # Get current branch
    curr_stdout, _, _ = run_git_command(["branch", "--show-current"], repo_path)
    current_branch = curr_stdout.strip()
    
    # Get fully merged branches
    merged_stdout, _, _ = run_git_command(["branch", "--merged"], repo_path)
    merged_branches = {b.strip("* ").strip() for b in merged_stdout.splitlines() if b.strip()}
    
    # Get detailed branch list with commit times
    branch_out, _, _ = run_git_command(["branch", "--format=%(refname:short)|%(committerdate:unix)|%(subject)"], repo_path)
    
    branches = []
    now = datetime.datetime.now(datetime.timezone.utc)
    
    stale_count = 0
    merged_count = 0
    
    for line in branch_out.splitlines():
        if not line.strip() or "|" not in line:
            continue
            
        name, timestamp_str, subject = line.split("|", 2)
        name = name.strip()
        
        try:
            timestamp = int(timestamp_str.strip())
            commit_date = datetime.datetime.fromtimestamp(timestamp, datetime.timezone.utc)
            age_days = (now - commit_date).days
        except Exception:
            age_days = 0
            commit_date = None
            
        # Categorize
        is_current = (name == current_branch)
        is_merged = (name in merged_branches) and not is_current
        is_stale = (age_days > 14) and not is_merged and not is_current
        
        if is_merged:
            category = "merged"
            merged_count += 1
        elif is_stale:
            category = "stale"
            stale_count += 1
        else:
            category = "active"
            
        branches.append({
            "name": name,
            "is_current": is_current,
            "last_commit_date": commit_date.strftime("%Y-%m-%d %H:%M:%S UTC") if commit_date else "Unknown",
            "age_days": age_days,
            "last_commit_subject": subject,
            "status": category
        })
        
    # General status assessment
    status = "healthy"
    if stale_count > 5 or merged_count > 3:
        status = "cluttered"
        
    return {
        "status": status,
        "current_branch": current_branch,
        "stale_branches_count": stale_count,
        "merged_branches_count": merged_count,
        "total_branches_count": len(branches),
        "branches": branches
    }


@mcp.tool()
def git_prune_branch(branch_name: str, force: bool = False, repo_path: str = ".") -> str:
    """
    Prunes (deletes) a local branch safely.
    Refuses to delete the currently checked-out branch.
    If 'force' is False, standard deletion is used, which alerts if the branch is not fully merged.
    Set 'force' to True to force-delete the branch.
    
    Parameters:
    - branch_name: The local branch to delete.
    - force: If True, execute 'git branch -D' (force delete), else 'git branch -d' (safe delete) (default False).
    - repo_path: Absolute or relative path to the git repository (default '.').
    """
    if not is_git_repo(repo_path):
        return "Error: Target directory is not a Git repository."
        
    # Check if currently active
    curr_stdout, _, _ = run_git_command(["branch", "--show-current"], repo_path)
    current_branch = curr_stdout.strip()
    
    if branch_name == current_branch:
        return f"Error: Cannot prune the currently checked out branch '{branch_name}'."
        
    # Check if branch exists
    branches_stdout, _, _ = run_git_command(["branch"], repo_path)
    existing_branches = {b.strip("* ").strip() for b in branches_stdout.splitlines()}
    if branch_name not in existing_branches:
        return f"Error: Branch '{branch_name}' does not exist locally."
        
    # Delete execution
    flag = "-D" if force else "-d"
    stdout, stderr, code = run_git_command(["branch", flag, branch_name], repo_path)
    
    if code == 0:
        return f"Successfully pruned branch '{branch_name}'!\n{stdout.strip()}"
    else:
        return (
            f"Failed to prune branch '{branch_name}' with safe deletion (exit code {code}).\n"
            f"Error details:\n{stderr.strip()}\n\n"
            f"Note: The branch may not be fully merged into your upstream branches. "
            f"If you are sure you want to discard its changes, re-call this tool with 'force=True'."
        )


# =====================================================================
# 2. RESOURCES (Read-Only Context Streams)
# =====================================================================

@mcp.resource("git://diff/unstaged")
def get_git_unstaged_diff() -> str:
    """
    Provides real-time view of unstaged code modifications in the active repository workspace.
    This acts as a live context stream so the AI knows what code you are editing.
    """
    if not is_git_repo("."):
        return "Not inside a Git workspace."
        
    stdout, _, code = run_git_command(["diff"])
    if code != 0:
        return "Error running git diff."
        
    return stdout if stdout.strip() else "Working tree has no unstaged code changes."


@mcp.resource("git://status")
def get_git_status() -> str:
    """
    Provides real-time view of file changes, staged state, and untracked files in the workspace directory.
    """
    if not is_git_repo("."):
        return "Not inside a Git workspace."
        
    stdout, _, code = run_git_command(["status"])
    if code != 0:
        return "Error running git status."
        
    return stdout


if __name__ == "__main__":
    # Start the FastMCP stdio server
    mcp.run()
