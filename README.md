# Knowledge Assistant Web Interface

This repository contains a self-contained FastAPI web interface for the Southwestern University knowledge assistant.

## Repository Layout

- `web_bridge.py`: FastAPI server that connects the web UI to the pipeline.
- `student-profile-chat.html`: HTMX-based chat and student profile interface.
- `university-knowledge-assistant/`: Supporting pipeline, knowledge base, and backend logic.

## Local Setup

### 1. Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Add environment variables

Create `university-knowledge-assistant/.env` from `university-knowledge-assistant/.env.example` and set:

```env
GEMINI_API_KEY=your_key_here
```

### 4. Run the server

Windows PowerShell:

```powershell
$env:PYTHONIOENCODING='utf-8'
python -m uvicorn web_bridge:app --host 127.0.0.1 --port 8000
```

Linux/macOS:

```bash
PYTHONIOENCODING=utf-8 python -m uvicorn web_bridge:app --host 0.0.0.0 --port 8000
```

Then open `http://127.0.0.1:8000` locally.

## GitHub Codespaces

This repository includes a `.devcontainer/devcontainer.json` configuration for Codespaces.

Once the Codespace starts:

1. Set the `GEMINI_API_KEY` secret in GitHub Codespaces secrets.
2. Start the app:

```bash
PYTHONIOENCODING=utf-8 python -m uvicorn web_bridge:app --host 0.0.0.0 --port 8000
```

3. Open forwarded port `8000`.
