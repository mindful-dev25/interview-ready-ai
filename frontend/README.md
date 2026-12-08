# Interview Ready AI Frontend

Next.js frontend for uploading resume context, submitting a job URL or pasted job description, reviewing generated interview answers, and generating a final prep report.

## Setup

```bash
npm install
cp .env.example .env.local
npm run dev
```

The app runs at `http://localhost:3000`.

## Structure

- `app/page.tsx` composes the page.
- `lib/hooks/` holds the session state and API actions (`useInterviewSession`) and resume input (`useResumeInput`).
- `components/Account.tsx` handles the optional sign-in. `AccountProvider` asks `GET /api/auth` whether signing in is possible and what this browser has left today, and holds the sign-in dialog. `AccountStatus` shows a **Guest** badge and **Sign in**, or **Sign out**, at the top right; `UsageNote` shows a guest's analyses left today next to **Analyze**, or "Unlimited analyses" when signed in. The page refreshes it after each analysis, revision and report. `lib/api.ts` sends the session cookie with every call (`credentials: "include"`), and `lib/types.ts` mirrors the backend response models.
- `components/` holds the UI pieces, built with React, TypeScript, and Tailwind CSS.
