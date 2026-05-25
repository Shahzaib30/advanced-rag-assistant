# Frontend

This is the Next.js client for the Advanced RAG Assistant. It delivers the branded chat experience, the protected admin dashboard, and the real-time interface for working with the backend API.

## Features

- Polished customer chat UI with streaming response.
- Quick prompts and session reset support.
- Protected dashboard for lead management, transcripts, analytics, and knowledge-base uploads.
- Responsive dark interface with motion-driven polish.

## Screenshots

### Chat Experience

![Customer support chat](../docs/screenshots/frontend-overview.png)

### Streaming Conversation

![Streaming chat interaction](../docs/screenshots/chat-ui.png)

### Admin Access

![Admin unlock screen](../docs/screenshots/admin-lock-screen.png)

### Knowledge Base Management

![Knowledge base panel](../docs/screenshots/knowledge-base.png)

## Setup

```bash
npm install
```

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
```

Run the app:

```bash
npm run dev
```

## Scripts

- `npm run dev` - Start the development server.
- `npm run build` - Build the production client.
- `npm run start` - Run the production build.
- `npm run lint` - Lint the codebase.

## Notes

- The client expects the backend to be available at the URL configured in `NEXT_PUBLIC_BACKEND_URL`.
- The dashboard stores its admin token in local storage for convenience during the session.
