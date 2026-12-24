# Git and GitHub

![Source Control](../screenshots/07_source_control.png)

## Source Control panel

Open it from the activity bar or with **Ctrl+Shift+G**.
- The current **branch**, with ↑ commits to push and ↓ commits to pull.
- A **commit message** box (Ctrl+Enter commits) and **✓ Commit**, whose menu also has **Commit & Push** and **Commit All**.
- **⇅ Sync** pulls from GitHub, then pushes your commits.
- **Staged Changes**, **Changes** and **Merge Conflicts**, with a letter per file: M modified, U new, D deleted, A added, R renamed, ! conflict.
- **Stage, Unstage, Discard** buttons and a right-click menu. **Double-click a file to see its changes** side by side.
- In a folder that isn't a repository yet: **Initialize Repository**, **Publish to GitHub…**, **Clone Repository…**.

## Branches

The status bar shows **⎇ branch ↑n ↓m**. Click it to switch branch (including branches only on GitHub) or create a new one.

## Signing in to GitHub

**Git → Sign in to GitHub…**
- **With your browser:** Py Design Studio shows a code, copies it and opens GitHub. Enter it there and click **Authorize**. This needs a GitHub OAuth App Client ID once (the build guide explains how to create one in two minutes).
- **With a token:** paste a personal access token.

Your sign-in is stored in the **system keychain**. Git uses it automatically for push and pull.

## Common tasks

| Task | Where |
|---|---|
| Put a new project on GitHub | Source Control → **Publish to GitHub…** (private by default) |
| Download a repository | **Git → Clone Repository…**: paste a URL or pick one of your repositories |
| See the repository online | **Git → Open on GitHub** |
| Get other people's changes | **⇅ Sync** or Git → Pull. Open files update automatically |

Files with unsaved edits are never overwritten by a pull or discard; Py Design Studio tells you which ones it skipped.

## Good to know

- There's no merge-conflict editor yet: conflicts are listed, and you fix them in the editor.
- SSH remotes use your own SSH keys. Py Design Studio's sign-in is used for HTTPS.
