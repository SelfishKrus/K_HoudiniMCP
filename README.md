# K_HoudiniMCP

A per-user Houdini 21.0 (Python 3.11) package for Windows and a single stdio MCP
server for all running instances. No fixed ports, shelf clicks or changes to HIP
files are needed. Only interactive Houdini starts the bridge. The MCP client
starts the router on demand.

## Install

Keep the checkout in a stable location. With Python 3.12 installed, run in PowerShell
from this directory (supply a full interpreter path if needed).

    .\install.ps1 -Python python -Codex

This creates a private virtual environment, writes a package descriptor under
Documents/houdini21.0/packages and registers K_HoudiniMCP in ~/.codex/config.toml.
Omit -Codex to print the configuration without updating Codex. Other MCP clients
can use the same command and arguments with stdio transport. Replace old fixed-port
client entries manually if applicable. Reload the client and open new Houdini
windows. Existing windows do not load newly installed startup scripts.

## Verify and use

1. Open two different saved scenes. Call `list_sessions` and verify both paths,
   PIDs and distinct ports against Houdini. Confirm the intended path before execution.
2. Use `find_session` with an absolute `hip`, a containing `project` folder, a
   `session_id` or a numeric `pid`. Selectors must agree. A project is based on
   the scene location, not the potentially shared JOB variable.
3. Pass the returned `hip` and `session_id` to `execute_python` along with
   `code` such as `result = hou.applicationVersionString()`. Use JSON-compatible
   results up to 8 MiB including the envelope. Print output stays in Houdini.
   Saving changes is explicit.
4. Save As and list again. The router reads live metadata. Opening the same HIP
   twice requires an ID to execute. New scenes also require an ID. Busy sessions
   can block automatic selection. Inspect unavailable entries before choosing a
   specific live session.

The UI event loop checks the selected identity and path immediately before
executing Python. Calls can block the UI. An error or timeout does not undo
changes. Inspect the scene before retrying. Dead Windows processes are pruned at
discovery. PID reuse or uncertain status can leave unavailable entries.

## Trust and removal

Only enable for trusted local clients. Python runs with your full user privileges.
The bridge listens on 127.0.0.1 with an OS-assigned port, authenticates both peers
and signs messages. Traffic is not encrypted. Per-session secrets live under
%LOCALAPPDATA%/K_HoudiniMCP/sessions. Never share that directory. Processes
with access to it can execute code. This is not an RPyC endpoint.

Set K_HOUDINI_DISABLE=1 before launching Houdini to skip startup. To uninstall,
close Houdini, remove K_HoudiniMCP.json from the package directory and remove
the K_HoudiniMCP server section from the client configuration before deleting
the checkout.
