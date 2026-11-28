# Build Log

A running record of what went wrong and what went right while building the collaborative document editor. Times are Nepal time, 28 November.

## Timeline

• 11:48 Started the assignment (4 hour limit, ends 3:48 pm).
• Decided on React + FastAPI + Postgres (Neon), deployed on Render and Vercel.
• Phase 1: backend core, tests, manual checks.
• Phase 2: frontend editor with auto-save.
• Phase 3: dashboard and sharing.
• Phase 4: file upload (.txt and .md), then .docx added.
• About 12:56 pm: Phases 1 to 3 verified, Phase 4 started.

## What went wrong

1. **pytest could not find the app module.**
   • Symptom: `ModuleNotFoundError: No module named 'app'` when I ran `uv run pytest -v` myself, even though Hydrogen had reported the tests passing.
   • Fix: asked Hydrogen to add a pytest path setting (`pythonpath = ["."]`) in pyproject.toml, without changing application code.
   • Result: both tests then passed.

2. **Server was slow to stop.**
   • Symptom: uvicorn with `--reload` hung when I tried to stop it.
   • Fix: opened a new terminal and closed the old one.

3. **The uv environment rebuild stalled.**
   • Symptom: after the pytest config change, uv deleted and recreated the virtual environment, and the test output did not appear.
   • Fix: pressed Control C and ran the test command again.

4. **A saved document looked empty once.**
   • Symptom: opening /document/1 showed an empty document right after I had saved content in it.
   • What I tried: typed new text, refreshed, then created another document and reopened document 1.
   • Result: the content loaded correctly every time afterwards, so I could not reproduce it.
   • Cause: not confirmed. I am keeping an eye on it.

5. **Failed commands during Phase 3.**
   • Symptom: Hydrogen's Phase 3 summary said "Ran 5 commands (3 failed)".
   • Result: it retried and finished, with all tests passing.
   

6. **Dashboard did not list documents after Phase 2.**
   • Symptom: after creating and saving a document, the dashboard showed no list.
   • Cause: expected. Phase 2 only built a New document button. Listing documents was planned for Phase 3.

## What went right

1. **Phase 1 backend.** Environment set up by Hydrogen with uv, 2 tests passed. I checked it on the running server through the API docs page: created a document as Alice (201), Alice could read it (200), Bob got a 403 on the same document.
2. **Phase 2 frontend.** 2 backend tests still passed and the frontend build succeeded. I created a document, renamed it, applied bold, italic, underline, headings and lists, saw "Saving" then "Saved", and the formatting persisted after a refresh. Switching to Bob showed the no-access message.
3. **Phase 3 sharing.** 5 backend tests passed and the frontend build succeeded. I tested the whole flow by hand:
   • Alice shared a document with Bob as a viewer.
   • Bob saw it under Shared with me. The toolbar was hidden, the title read-only, and nothing could be edited.
   • Alice changed Bob to editor. The access list updated in place, with Bob listed once.
   • Bob could then edit, and his changes saved and survived a refresh.
4. **Delete.** Owner-only delete works from the dashboard.
5. **Phase 4 upload (.txt and .md).** 8 backend tests passed and the frontend build succeeded. The Import file button and its file type hint appear on the dashboard. 
6. **Scope addition.** Since I was ahead of schedule, I decided to add .docx import using the mammoth library. This was my own decision, not part of the plan.
