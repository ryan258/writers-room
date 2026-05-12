# Setup

## 1. Create the environment

Preferred:

```bash
uv sync --group dev
```

Fallback without `uv`:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 2. Configure credentials

```bash
cp .env.example .env
```

Required:

```bash
OPENROUTER_API_KEY=sk-or-v1-...
```

Optional for experimental voice playback:

```bash
OPENAI_API_KEY=
ELEVENLABS_API_KEY=
```

## 3. Run the product

CLI:

```bash
./start.sh
```

Web:

```bash
./start_web.sh
```

Direct commands:

```bash
uv run python main.py --help
uv run uvicorn web.app:app --reload --port 5001
```

## 4. Verify

```bash
uv run pytest -q
```

The web UI is served at [http://localhost:5001](http://localhost:5001).
