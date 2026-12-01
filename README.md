# ContractIQ

[![CI](https://github.com/Abhinav-836/contractiq/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhinav-836/contractiq/actions/workflows/ci.yml)

Upload a contract and get back a plain-English review: an executive summary, a 0–100 risk score, every important clause rated low / medium / high with the reason, the obligations you're signing up for (with due dates), and alerts for the parts that need attention before you sign.

**Live:** [contractiq-ten.vercel.app](https://contractiq-ten.vercel.app)

| | |
|---|---|
| **Frontend** | Next.js 16 (App Router), React 19, TanStack Query, Tailwind CSS 4 — deployed on Vercel |
| **Backend** | FastAPI, async SQLAlchemy 2, JWT auth — deployed on Render |
| **Database** | SQLite locally, PostgreSQL in production (uploaded files are stored in the database, so redeploys don't lose them) |
| **AI** | Ollama Cloud (`gpt-oss:20b`) by default, with Gemini and OpenAI as automatic fallbacks |

## How it works

```
upload (.pdf / .docx / .txt)
  ─► text extraction ─► scanned PDF? ─► OCR with Gemini
  ─► parser agent      contract type, parties, dates
  ─► risk agent        is this actually a contract?  no ─► stop, say what it is
                       yes ─► summary, risk score, clause-by-clause risk, recommendations
  ─► obligation agent  who must do what, by when, priority
  ─► saved ─► obligations list + alerts (high-risk clauses, high-priority obligations)
```

Analysis runs in the background after upload; the contract shows as *processing* until it finishes or fails.

- **Not-a-contract check.** Invoices, resumes, articles and lorem-ipsum text are recognised and reported as what they are, instead of being forced into a fake risk review.
- **Scanned PDFs.** If a PDF has under 100 characters of text, it's sent to Gemini for OCR (needs `GEMINI_API_KEY`). Password-protected PDFs and legacy `.doc` files are rejected with a clear message.
- **Provider fallback.** The provider in `LLM_PROVIDER` is tried first, then every other configured provider in the order Ollama → Gemini → OpenAI. If all of them fail, the analysis is marked failed and you can re-run it. The mock provider is only used when you explicitly set `LLM_PROVIDER=mock` — it is never used to fill in for a failed real provider, so you never see made-up results.

## Features

- **Dashboard** — contract counts, risk distribution, open obligations, unread alerts
- **Contract review** — summary, risk bar, key dates, parties, clause cards with risk level and explanation, negotiation recommendations
- **Obligations** — extracted automatically; filter, edit, mark complete
- **Alerts** — created for high-risk clauses and high-priority obligations; mark read / read all
- **Re-analyse** any contract (e.g. after configuring a better model)
- **Accounts** — register / login with JWT; **Account settings** (from the avatar menu) to change your name, sign-in email and password — email and password changes need your current password. **Forgot password** on the sign-in page emails a reset link (30 minutes, single use). New accounts and changed emails get a **confirm your email** link; until it's clicked you can still share signing and invite links yourself, but ContractIQ won't email outsiders on your behalf. Password and email changes send a notice to the account
- **Team workspaces** — every account has a personal workspace; create shared ones for a team and switch between them from the header. Contracts, reviews, obligations and alerts belong to a workspace, and everyone in it sees the same ones
- **Roles** — *owner* (one per workspace), *admin* (invite people, manage members, delete any contract), *member* (upload, re-run reviews, update obligations and alerts, delete their own uploads), *viewer* (read-only)
- **Approvals** — ask named people in the workspace to sign off a reviewed contract. Every reviewer must approve; one rejection (which needs a reason) sends it back. Reviewers can be any role, viewers included, so someone in finance can approve without being able to edit. The **Approvals** page lists what's waiting for you (with a count in the nav), what you asked for, and everything open; each contract shows its approval status and history
- **E-signature (built in, free)** — send a reviewed contract to 1–10 people, teammates or outsiders. Each gets a private signing link (no account needed): they read the document, type their full name and tick a consent box, or decline with a reason. Everyone must sign; one decline closes it. Each signature records the time, IP address and browser, and the SHA-256 of the exact file sent is checked again at every signature. When everyone has signed there's a **signature certificate** with the full audit trail, and a **signed PDF** to download — the original pages with a footer naming the signing record, the certificate pages, and the original file attached unchanged so its SHA-256 can be checked. The finished PDF is also **digitally sealed** (a PAdES signature with ContractIQ's own key, plus a free RFC 3161 timestamp from DigiCert when it answers), so any PDF reader's signature panel shows if the file was changed afterwards. Signers can download it from their link too. The sender or an admin can cancel, or issue a new link if one is lost
- **Email notifications (optional)** — when email is set up, signers get their private signing link by email (and a new email if a link is reissued), everyone gets the signed PDF attached when the last person signs, the sender hears about a decline with the reason, reviewers are emailed when their approval is needed and the requester when it's decided. Each signer shows *Emailed* or *Email failed*, successful sends appear in the signing audit trail, and links are still shown once so they can also be shared by hand. Sending happens after the change is saved, so a slow or failing email never breaks the action. For a signer who hasn't signed yet, **Email reminder** sends a fresh link with reminder wording (at most once an hour per signer)
- **Invite links** — admins create links that join as a chosen role, expire after 1–30 days and can be limited to a number of people; links can be revoked, and only a hash of each link is stored. With email set up, a link can also be emailed straight to the person you're inviting

## Run locally

Needs Python 3.10+ and Node 20+.

**Backend** (http://localhost:8000, API docs at `/docs`)

```bash
git clone https://github.com/Abhinav-836/contractiq.git
cd contractiq/backend
python -m venv venv
venv\Scripts\activate                # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

cp ../.env.example .env              # Windows: copy ..\.env.example .env
python main.py
```

The example config uses `LLM_PROVIDER=mock`, so you can click through the whole app without any API key. For real analysis, set a provider and its key (see below).

**Frontend** (http://localhost:5173)

```bash
cd contractiq/frontend
npm install
echo NEXT_PUBLIC_API_URL=http://localhost:8000 > .env.local
npm run dev
```

## Configuration

Backend settings are read from `backend/.env` (template: `.env.example`).

| Variable | Default | Notes |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama`, `gemini`, `openai` or `mock` |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `https://ollama.com` / `gpt-oss:20b` | Use `http://localhost:11434` and `OLLAMA_IS_CLOUD=false` for a local Ollama |
| `OLLAMA_API_KEY` | — | Required for Ollama Cloud |
| `GEMINI_API_KEY` / `GEMINI_MODEL` | — / `gemini-1.5-flash` | Also enables OCR for scanned PDFs |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | — / `gpt-4o-mini` | |
| `DATABASE_URL` | `sqlite+aiosqlite:///./contractiq.db` | Production: `postgresql+asyncpg://user:pass@host/db` |
| `ALLOWED_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Comma-separated frontend URLs (trailing slashes are stripped) |
| `MAX_FILE_SIZE_MB` | `20` | |
| `SECRET_KEY`, `JWT_SECRET` | dev values | **Must** be changed when `APP_ENV=production` — the server refuses to start otherwise |
| `SEED_DEV_USER` | `false` | `true` creates `test@example.com` / `test1234` on an empty database (local only) |
| `EMAIL_PROVIDER` | `none` | `none` (off), `console` (log emails instead of sending — local dev), `brevo` or `resend` |
| `EMAIL_FROM` / `EMAIL_FROM_NAME` | — / `ContractIQ` | Sender address. Brevo: any address you've verified as a sender (a Gmail works). Resend: an address on a domain you've verified |
| `BREVO_API_KEY` / `RESEND_API_KEY` | — | API key for the chosen provider |
| `APP_URL` | first `https://` origin in `ALLOWED_ORIGINS` | Frontend address used for links in emails |
| `EMAIL_DAILY_LIMIT` / `EMAIL_DAILY_LIMIT_PER_WORKSPACE` | `280` / `100` | Caps on emails sent in 24 hours (Brevo's free plan allows 300/day); emails over a cap are skipped and shown as not emailed |
| `GOOGLE_CLIENT_ID` | — | Turns on "Continue with Google". OAuth client ID (type *Web application*) from Google Cloud Console; add your frontend URL under *Authorized JavaScript origins*. The frontend reads it from `/api/v1/features`, so nothing is needed on Vercel |

Email goes through the provider's HTTPS API, not SMTP: Render's free plan blocks outgoing SMTP ports (25, 465, 587).

Frontend: `NEXT_PUBLIC_API_URL` — the backend URL, no trailing slash.

## API

All routes are under `/api/v1`; everything except register, login, Google sign-in and the invite preview needs a `Bearer` token. Full interactive docs at `/docs`.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PATCH /auth/me` (name, email, password), `POST /auth/forgot-password`, `GET/POST /auth/reset-password`, `POST /auth/verify-email`, `POST /auth/resend-verification` |
| Contracts | `GET /contracts`, `GET /contracts/stats`, `POST /contracts/upload`, `GET /contracts/{id}`, `POST /contracts/{id}/analyze`, `DELETE /contracts/{id}` |
| Analysis | `GET /analysis/contract/{contract_id}`, `GET /analysis/{id}` |
| Obligations | `GET /obligations`, `GET /obligations/stats`, `GET/PATCH/DELETE /obligations/{id}`, `PATCH /obligations/{id}/complete` |
| Alerts | `GET /alerts`, `GET /alerts/stats`, `PATCH /alerts/{id}/read`, `POST /alerts/mark-all-read`, `DELETE /alerts/{id}` |
| Workspaces | `GET/POST /workspaces`, `PATCH/DELETE /workspaces/{id}`, `GET /workspaces/{id}/members`, `PATCH/DELETE /workspaces/{id}/members/{user_id}` |
| Invite links | `GET/POST /workspaces/{id}/invites` (optional `email` to send it), `DELETE /workspaces/{id}/invites/{invite_id}`, `GET /invites/{token}` (public preview), `POST /invites/{token}/accept` |
| Approvals | `GET /approvals?scope=waiting\|requested\|all&status=`, `GET /approvals/stats`, `GET/POST /approvals/contract/{contract_id}`, `POST /approvals/{id}/decision`, `POST /approvals/{id}/cancel` |
| Features | `GET /features` → `{"email": true/false}` (no login) |
| Signatures | `GET/POST /signatures/contract/{contract_id}`, `GET /signatures/{id}` (certificate + audit trail), `GET /signatures/{id}/signed-pdf`, `POST /signatures/{id}/signers/{signer_id}/link` (`?send_email=false`, `?reminder=true`), `POST /signatures/{id}/cancel` |
| Signing (public, link token) | `GET /sign/{token}`, `GET /sign/{token}/document`, `GET /sign/{token}/signed-pdf`, `POST /sign/{token}/sign`, `POST /sign/{token}/decline` |
| Status | `GET /health`, `GET /api/v1/llm/status` (active provider and fallback chain) |

Data routes (contracts, analysis, obligations, alerts) act on the workspace named in the `X-Workspace-Id` header, or on your personal workspace when it's left out. A workspace you're not in returns `404`; a viewer trying to change something gets `403`.

## Project structure

```
backend/
  apps/api/        FastAPI app, routes, startup
  modules/         users, workspaces, approvals, signatures, notifications, contracts, analysis, obligations, alerts (api / service / repository / models)
  migrations/      Alembic migrations (run automatically on startup)
  tests/           pytest: workspaces, roles, invites, approvals, signatures, email notifications, account settings, password reset and email confirmation, access isolation
  ai/agents/       parser → risk → obligation pipeline
  ai/llm/          Ollama, Gemini, OpenAI, mock clients + provider router
  ai/prompts/      risk analysis prompt (risk.yaml)
  ingestion/       PDF / DOCX / TXT extraction, Gemini OCR
  core/            config, security, logging
frontend/
  app/             Next.js routes: dashboard, contracts, upload, obligations, approvals, alerts, team, invite/[token], sign/[token], signatures/[id], login, register
  components/      clause review, risk bar, contract table, auth form
  lib/             API client, queries, session
```

## Database migrations

Schema changes are [Alembic](https://alembic.sqlalchemy.org) migrations in `backend/migrations/`, applied automatically when the server starts. A database created before migrations existed is detected, stamped at the baseline, and upgraded; on Postgres an advisory lock stops two instances from migrating at once.

After changing a model, from `backend/`:

```bash
alembic revision --autogenerate -m "describe the change"   # then review the generated file
```

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

They use a throwaway SQLite database and the mock LLM. To run them against Postgres, point `TEST_DATABASE_URL` at an empty database. GitHub Actions runs them on every push against both SQLite and Postgres, checks that the migrations match the models, and builds the frontend (`.github/workflows/ci.yml`).

## Limitations

- Only the first ~15,000 characters of a contract are sent to the model, so very long agreements are reviewed on their opening sections.
- Analysis runs as a background task inside the API process, not a separate worker queue. If the server restarts mid-analysis (common on Render's free tier), that contract is marked failed on startup and needs a re-analyse.
- Alert read/unread state is shared by everyone in a workspace.
- Ownership of a workspace can't be transferred yet.
- Re-running a review doesn't reset an earlier approval.
- Email is optional. Without it, the sender copies the signing links (or uses the "Email it" button, which opens their own mail app). Links are shown once and stored only as a hash, so an email can't be re-sent with an old link — use *New link* instead.
- On Brevo's free plan, emails carry a small "Sent with Brevo" footer and are capped at 300 a day. Sending from a Gmail address through Brevo can land in spam for some recipients; a verified domain fixes that.
- E-signature is a simple electronic signature with an audit trail — not an Aadhaar eSign or a certificate-based (DSC) digital signature. The PDF seal is ContractIQ's own (self-issued) certificate: it proves the file is unchanged since sealing, but readers list the signer as not yet trusted. Whether it's enough for a given document depends on the law that applies to it; this isn't legal advice.
- This is an AI review to speed up reading a contract, not legal advice.

---

Built by **Abhinav Ashutosh** · [GitHub](https://github.com/Abhinav-836)

## License

MIT. See [LICENSE](LICENSE).
