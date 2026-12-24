# AI chat and completion

Py Design Studio can use an AI model **on your computer (Ollama)** or **in the cloud (Anthropic Claude, or any OpenAI-compatible service)**. Nothing is sent anywhere until you choose a provider.

## Setting up a model

**Preferences → AI Models** (or AI → AI Models…).

| Provider | What you need |
|---|---|
| **Ollama** (local, free, works offline) | Install it from ollama.com, then in a terminal: `ollama pull qwen2.5-coder:7b` (chat) and `ollama pull qwen2.5-coder:1.5b` (completion) |
| **Anthropic (Claude)** | An API key from console.anthropic.com → **Set Key…** |
| **OpenAI-compatible** | The address and a key. Works with OpenAI, OpenRouter, Groq, and local servers like LM Studio (`http://localhost:1234/v1`, no key) |

Click **Refresh List** to see the models available, then pick one. Chat and completion can use different providers. API keys are kept in the **system keychain**.

![AI Models](../screenshots/27_ai_models.png)

With a cloud provider, the current file, any selected lines and anything the AI reads with tools are sent to that company. Ollama keeps everything on your computer.

## AI line completion (grey text)

![Ghost text](../screenshots/25_ai_ghost_text.png)

Turn it on in **Preferences → Code Completion** or **AI → AI Line Completion**. As you type, a suggestion for the rest of the line (or a few lines) appears in grey ("ghost text").
- **Tab** accepts it, **Esc** dismisses it, and typing carries on as normal.
- **Alt+\\** asks for a suggestion right away.
- Suggestions appear when the cursor is at the end of the code on a line.
- Small, fast models work best (e.g. qwen2.5-coder:1.5b, Claude Haiku).

## AI chat

Open it from the speech-bubble icon, **Ctrl+Alt+I**, or **AI → AI Chat**.

![AI chat](../screenshots/20_ai_chat.png)

- Type a question and press **Enter** (Shift+Enter adds a line).
- **Current file** sends the open file and any selected lines with your question.
- **Py Design Studio tools** lets the AI read files, make changes, build, run and debug. **Changes ask you first**, with the exact diff (see [AI tools and permissions](11-ai-tools-and-permissions.md)). Each step shows in the chat: ✔ done, ✖ error, 🚫 denied.
- Code blocks have **Insert at cursor** and **Copy**.
- **Stop** interrupts. **New Chat** starts over.
- The **AI menu** has shortcuts: Explain This File, Explain Selection, Fix Problems in This File.
