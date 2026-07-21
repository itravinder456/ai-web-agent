# AI Web Agent — Frontend

Next.js 16 (App Router) chat UI for the AI Web Agent. Streams the backend's Server-Sent Events response token-by-token and renders it as markdown.

See the [root README](../README.md) for the full architecture overview, environment variables, and Docker Compose setup.

## Getting started

```bash
npm install
echo "NEXT_PUBLIC_BACKEND_URL=http://localhost:8000" > .env.local
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

## Project structure

- `src/app/` — root layout and page (App Router)
- `src/components/ChatUI.tsx` — main chat interface, SSE rendering, markdown output
- `src/services/api.ts` — SSE streaming client for the backend

## Scripts

| Command         | Description                    |
| ---------------- | ------------------------------- |
| `npm run dev`     | Start the dev server            |
| `npm run build`   | Production build                |
| `npm run start`   | Serve the production build      |
| `npm run lint`    | Run ESLint                       |
