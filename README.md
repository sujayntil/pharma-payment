# Portal: pharma collections

The Portal tracks every invoice, collection and customer for the business, on phone and laptop. Bills come in from Tally; MRs collect payments in the field; Admins see everything.

- **Current version:** see the top of [CHANGELOG.md](CHANGELOG.md), or the avatar menu in the app.
- **What changed and when:** [CHANGELOG.md](CHANGELOG.md), plus a Release page for each new version under **Releases** on GitHub.

---

## Who uses it

| | Admin | MR |
| --- | --- | --- |
| Sees | All customers, invoices, collections and MRs | Only their own customers and invoices |
| Main pages | Dashboard, Insights, Margin calculator, Invoices, Customers, Collections, Import, MR performance, Users, Audit log | Home (with Needs your attention), Customers, Invoices |
| Can | Import from Tally, edit and delete, reverse payments, export Excel / PDF, manage users | Record collections, update a customer's phone numbers |
| Phone alerts | When anyone records or reverses a payment (never their own) | When the office records a payment for their customer |

---

## How an update goes live

Every change is pushed to the `main` branch on GitHub. Then:

1. **The website rebuilds by itself** within a few minutes. Nothing to do.
2. **The backend (server) on Render only updates when you redeploy it.**

**Do I need to redeploy?** Each version in [CHANGELOG.md](CHANGELOG.md) says one of:

| It says | What to do |
| --- | --- |
| Website only | Nothing. Wait a few minutes and refresh the app. |
| Backend redeploy needed | Render → the backend service → **Manual Deploy → Deploy latest commit**. |
| No redeploy needed | Nothing (documents or housekeeping only). |

**Check which version is live:** open the app → tap your avatar (top right). The version number is at the bottom of the menu.

---

## If an update goes wrong

- **Backend:** Render → the backend service → **Events** (or Deploys) → pick the previous deploy → **Rollback**. This takes about a minute.
- **Website:** ask for a rollback to the last good version (for example "go back to v2.7.1"). The change is undone on GitHub and the website rebuilds by itself.
- Every version is tagged on GitHub (`v2.7.1`, `v2.7.2`, …) automatically, so any exact version can be found or restored.

---

## Server settings (Render → Environment)

Only the **names** are listed here. Values (keys, passwords) live **only** in Render, never in this repo or in chat.

| Setting | What it's for | Needed? |
| --- | --- | --- |
| `DATABASE_URL` | The database address | Yes |
| `SECRET_KEY` | Signs logins. Long and random; the server won't start if it's weak | Yes |
| `CORS_ORIGINS` | Your website address, so only your site can call the server | Recommended |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | Phone alerts | Yes, for alerts |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Reading invoice photos with AI | Optional |
| `UPLOAD_DIR` | Where invoice photos are kept | Optional |
| `ENABLE_API_DOCS` | Developer help pages. Leave **missing or false** in production | No |

---

## Phone alerts: handle with care

Alerts were hard to get right. These files control them and should only be changed on purpose, with testing:

- `vite-project/public/sw.js`: receives alerts on the phone
- `vite-project/src/components/common/PaymentAlerts.jsx`: in-app alerts and the bell
- `backend/app/push.py`: who gets which alert
- `backend/app/routers/notifications.py`: turning alerts on/off, Send test

If someone stops getting alerts: on their phone, bell → **Send test**. iPhones must open the app from the Home Screen icon and allow notifications in Settings.

---

## Good habits

- Give every Admin a strong, unique password. If a phone is lost or someone leaves, reset their password (this signs them out everywhere) or delete the user.
- Keep Tally imports up to date: Insights and the MR "Losing" list read the bills in the app.
- Download a backup regularly (Admin → avatar menu → Backup), and keep Render's database backups on.

---

## For developers

**Code**

- `vite-project/`: the website (React 19, Vite, Mantine 9). Phone and laptop, light and dark.
- `backend/`: the server (FastAPI, SQLAlchemy, PostgreSQL).
- `backend/migrations/`: SQL changes, applied in number order.
- `backend/tests/`: automatic tests (they run on SQLite, no database needed).

**Run it on your computer**

```bash
# Server
cd backend
cp .env.example .env            # fill in DATABASE_URL and SECRET_KEY
pip install -r requirements.txt
uvicorn app.main:app --reload   # http://localhost:8000

# Website (second terminal)
cd vite-project
npm install
npm run dev                     # http://localhost:5173
```

Or start the server and database together with `docker compose up --build`.

**Before every push**

```bash
cd backend && python -m unittest discover -s tests    # all tests must pass
cd vite-project && npm run lint && npm run build       # no errors
```

**Releasing a version**

1. Raise `version` in `vite-project/package.json` (new feature: 2.7 → 2.8; fix: 2.7.2 → 2.7.3).
2. Add the version at the top of `CHANGELOG.md`: date, "Website only" / "Backend redeploy needed", and a few plain lines.
3. Commit with a message that starts with the version (`v2.7.4: what changed`) and push to `main`.
4. GitHub does the rest (`.github/workflows/release.yml`): it tags the version and creates its Release page from that CHANGELOG section. Any past version without a tag gets one too.
