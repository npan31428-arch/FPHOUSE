# Universal Video Connect

Public responsive video catalog with a FastAPI backend and provider-hosted iframe playback. Intended for one Render Free web service.

## Before deployment

The bearer key pasted into chat should be considered exposed. Rotate it and use the new key only as the Render environment variable `PROVIDER_API_KEY`. Never put it in browser JavaScript, HTML, Android code, or a public GitHub repository.

The known upstream list endpoint is `GET /videos?per_page=5`. This app requests `GET /videos?per_page=N&page=N`. The supplied embed pattern is used as `https://pornapi.sbs/?vl_embed=VIDEO_ID&app=EMBED_APP_ID`.

Confirm the provider permits public catalog display and embedding, and that you have rights to display the material. Add jurisdiction-appropriate age/access controls before public launch. This starter does not bypass provider restrictions.

## Render Free deployment

1. Upload this folder's contents to a GitHub repository.
2. In Render select **New + → Blueprint**, connect the repository, and apply `render.yaml`.
3. In the Render service Environment settings add:
   - `PROVIDER_API_KEY`: newly rotated bearer key
   - `EMBED_APP_ID`: provider-issued embed application ID
4. Deploy and test `/api/v1/health`, then `/`.

Render Free services can sleep after inactivity and have ephemeral filesystems. This app intentionally does not store uploads or permanent local data. First request after idle may be slow.

## Local run

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env
# Edit .env with PROVIDER_API_KEY and EMBED_APP_ID
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`; API docs at `/docs`.

## API routes

- `GET /api/v1/health`
- `GET /api/v1/videos?page=1&per_page=20&search=term`
- `GET /api/v1/videos/{video_id}` (assumes the provider supports this detail route)
- `GET /api/v1/videos/{video_id}/embed`

The exact upstream JSON schema was not included. The adapter handles common wrappers and field names; inspect a real response and tune `normalize_listing()` and `normalize_video()` for exact metadata mapping. Search currently filters the fetched page only; provider-wide search needs its documented query parameter. The detail endpoint is an unverified assumption and should be adjusted if unsupported.

No user login is enabled because public access was requested. The upstream bearer key remains server-side. In-memory cache is temporary and resets on restart.
