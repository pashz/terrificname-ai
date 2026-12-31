# TerrificName AI

Say a business idea and hear which names of a fixed collection fit it. A small voice demo: the browser listens and speaks, a Python server asks Claude, and every name that comes back is checked against the list before it is spoken.

The names in `data/domains.json` are a personal collection used as test data. None of them is for sale.

It was first built for ElevenHacks in May 2026 and rebuilt in December 2026. The other notes in this repository describe the first version.

## How it works

1. The browser turns speech into text (Web Speech API). Typing works too.
2. `POST /chat` takes one idea of 3 to 400 characters: `{"text": "a bakery for dogs"}`.
3. Claude picks two or three names in a fixed shape. A name that is not in the list is dropped.
4. The browser reads the answer aloud with its own voice.

## Keys and limits

- There is no voice key: the browser speaks. The one secret is the Anthropic key, and it stays on the server.
- One visitor may send about 10 ideas an hour, the whole server 100 a day.
- Long, slow or odd requests are refused before the model is asked, and so are requests that a browser sends from another website.
- The server has three addresses: `/`, `/chat` and `/health`.

The limits live in memory, so they start anew whenever the server restarts or wakes from sleep. Before the page goes online, set a spending limit on the key at Anthropic. That is the limit to rely on.

## Run it

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...
python server.py            # http://localhost:8000
```

| Setting | Default |
|---|---|
| `ANTHROPIC_API_KEY` | none; without it the page opens and `/chat` answers 503 |
| `CLAUDE_MODEL` | `claude-haiku-5-5` |
| `IDEAS_PER_VISITOR_PER_HOUR` | 10 |
| `IDEAS_PER_DAY` | 100 |

Tests, with a stand-in for Claude: `pip install pytest httpx` and `python -m pytest -q`.
