# Frontend

The Next.js chat page and admin dashboard.

```bash
npm install
npm run dev
```

The backend address comes from `NEXT_PUBLIC_BACKEND_URL` (default `http://localhost:8000`). Set it in `.env.local` if yours is different.

| Path | Purpose |
|---|---|
| `app/page.tsx` | Chat |
| `app/dashboard/page.tsx` | Admin dashboard |
| `components/message-bubble.tsx` | Messages, citations and sources |
| `lib/chat-stream.ts` | Reads the streamed reply |

Checks: `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

The dashboard keeps the admin token in the browser's local storage until you press **Lock**.
