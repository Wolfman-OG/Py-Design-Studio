# AI tools and permissions (MCP)

Py Design Studio has a built-in **MCP server**, so AI tools such as **Claude Code, Claude Desktop** and local AI apps can work inside Py Design Studio: read your project, make changes, build, run, debug and commit, with your approval.

## Connecting an AI tool

**AI → Connect AI Tools…**

![Connect AI Tools](../screenshots/24_connect_ai_tools.png)

1. Tick **Turn on the MCP server**. AI tools can only connect while Py Design Studio is open.
2. Then:
   - **Claude Code:** click **Copy** (or **Run in Py Design Studio's Terminal**) and run the command once. In Claude Code, `/mcp` shows Py Design Studio as connected.
   - **Claude Desktop:** click **Add Py Design Studio to Claude Desktop**, then restart Claude Desktop.
   - **Other tools:** copy the settings block, or use the address and token.

The 🤖 MCP button in the status bar shows the server is on and who's connected.

## Approving changes

When an AI tool (or Py Design Studio's own AI chat) wants to change something, Py Design Studio shows **who** is asking, **what**, and for files **the exact changes**:

![Approval prompt](../screenshots/21_mcp_approval.png)

- **Allow:** just this once.
- **Always Allow … in This Project:** that kind of action won't ask again in this project.
- **Deny:** the AI is told not to retry and to ask you instead.

| What the AI wants to do | Asks you? |
|---|---|
| Look at files, problems, output, Git status | Never |
| Change or create files, commit | Yes (or Always Allow) |
| Delete files (to the trash) | Yes (or Always Allow) |
| Build, run, debug, install extensions, package | Yes (or Always Allow) |
| Run a shell command | Yes, even in Trusted mode |
| Push to GitHub, Cloud Build, open another folder | **Every time** |

## Access levels

In Connect AI Tools or **Preferences → AI & MCP**:
- **Read only:** AI tools can look but not change anything.
- **Ask me** (default): changes, builds and runs need your OK.
- **Trusted:** changes, builds and runs happen without asking (shell commands, pushing and other folders still ask).

Also there: extra folders AI tools may use, **Forget All "Always Allow" Choices**, and whether changed files open in the editor.

## Safety

- AI tools only see the **open project** (plus folders you allow). Files inside `.git` can't be changed.
- The server only accepts connections from **this computer** and needs a secret token (**New Token** replaces it).
- "Always Allow" choices are stored in your settings, not in the project.

## AI Activity

The **AI Activity** tab lists every request: time, AI tool, action, result and how long it took. Double-click a row for the details.
