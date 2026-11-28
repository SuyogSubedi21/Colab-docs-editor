## Key Prompt 1: Planning

```
I have a strict 4-hour timebox to build a lightweight collaborative document editor (inspired by Google Docs) for a take-home assessment. I need a plan before writing code.

Stack (decided):
- Frontend: React (Vite) + TipTap editor
- Backend: FastAPI (Python) + SQLAlchemy
- Database: Postgres (Neon free tier); SQLite for local dev
- Deploy: FastAPI on Render, frontend on Vercel or Render static site

Required features:
1. Create, rename, edit, save and reopen documents. Rich text: bold, italic, underline, headings, bulleted/numbered lists. Store content as TipTap JSON so formatting persists.
2. File upload: import .txt and .md files to create a new editable document (only these types, stated in UI and README).
3. Sharing: each document has an owner; owner can grant access to another user by email; dashboard shows "My documents" vs "Shared with me" separately.
4. Persistence after refresh, including sharing data.
5. Mocked auth: 3 seeded users, a simple user switcher (send user id in a request header). No real login.
6. Basic validation and error handling, plus at least one meaningful pytest test (e.g. a non-owner cannot access an unshared doc).

Out of scope (deliberate cuts): real-time collaboration, comments, version history, real authentication, .docx import.

Give me:
1. A minimal project structure (keep it small, one clear job per file)
2. The database schema
3. The API endpoints list
4. A build order that gets a working end-to-end slice as early as possible
Do not write code yet.
```

## Key Prompt 2: Approve plan with changes and start Phase 1

```
Your plan is approved with these changes. Apply them, then start Phase 1.

1. Role-based sharing (viewer / editor):
   - Add a `role` column to document_shares: "viewer" or "editor" (default "viewer").
   - POST /api/documents/{id}/share payload becomes { "email": "...", "role": "viewer" | "editor" }. Validate the role. If the user already has access, update their role instead of erroring.
   - PUT /api/documents/{id}: allowed only for the owner or an editor. A viewer gets 403.
   - GET /api/documents/{id}: allowed for owner, editor and viewer. Return the current user's role ("owner", "editor" or "viewer") so the frontend can show a read-only editor for viewers.
   - DELETE and share stay owner-only.
   - Reject sharing a document with its own owner (400). Unknown email returns 404 with a clear message.

2. Schema fix: documents.updated_at must update automatically on every edit (SQLAlchemy onupdate).

3. Environment setup (do this yourself, do not ask me to do it manually):
   - Create the backend/ folder and initialise it with uv (uv init).
   - Create the virtual environment with uv and add all dependencies via uv add (fastapi, uvicorn, sqlalchemy, psycopg2-binary, pydantic, python-multipart, pytest, httpx).
   - Generate a requirements.txt from it for Render deployment.
   - uv is only for the backend; the frontend will use npm + Vite later.

4. Build order change: after Phase 2, deploy a basic version (backend on Render with Neon, frontend on Vercel) so a live URL exists early. Then continue with sharing and upload, redeploying as we go.

5. Tests for Phase 1 (pytest, SQLite in-memory):
   - Non-shared user gets 403 on GET.
   - Viewer gets 403 on PUT; editor can PUT.

Now implement Phase 1 only: environment setup, database, models, schemas, deps (X-User-Id header), seeding of Alice, Bob and Charlie, document create/get/update endpoints, and the tests above. Keep it simple, one clear job per file, no extra abstraction layers. When done, show me the commands to run the server and the tests.
```

## Key Prompt 3: Phase 2, frontend editor and persistence

```
Phase 1 is done and the tests pass. Now implement Phase 2: the frontend editor and persistence. Work inside a new frontend/ folder. Keep it simple, one clear job per file, no extra abstraction layers.

Setup (do it yourself):
- Create a Vite + React app in frontend/ using npm.
- Install @tiptap/react, @tiptap/starter-kit and @tiptap/extension-underline, plus react-router-dom.
- Read the API base URL from VITE_API_URL, defaulting to http://localhost:8000.
- Make sure the backend CORS config allows the frontend origin (localhost:5173 for dev, and an environment variable for the deployed frontend URL).

Build:
1. src/api/client.js: a small fetch wrapper that attaches the X-User-Id header from the current user and handles errors clearly.
2. Active user: a React context holding the current user, saved in localStorage. The Navbar has a dropdown to switch between Alice, Bob and Charlie. Add GET /api/users to the backend if it doesn't exist.
3. Editor.jsx: a TipTap editor with a toolbar for bold, italic, underline, headings (H1 to H3), bullet list and numbered list. The editor must be read-only if the user's role is "viewer".
4. DocumentPage.jsx at /document/:id: load the document, show an editable title that renames the document, and the editor.
5. Auto-save: save the title and content about 1 second after the user stops typing (debounce). Do not send overlapping saves. Show a clear status next to the title: "Saving...", "Saved" or "Error saving". Viewers never save.
6. A minimal Dashboard at / with a "New document" button that calls POST /api/documents and opens the new document. Listing documents comes in Phase 3.
7. Basic error handling: show a clear message for 403 (no access) and 404 (not found).

Backend: add the GET /api/users endpoint and the CORS settings if they are missing. Do not change the permission logic.

When done, tell me the exact commands to run the frontend and the backend together, and what I should click to verify: create a doc, format text, refresh the page and confirm the formatting persisted. Do not start Phase 3.
```

## Key Prompt 4: Phase 3, dashboard and sharing

```
Phase 2 is verified and working. Now implement Phase 3: dashboard and sharing.

Backend:
1. GET /api/documents returns { "owned": [...], "shared": [...] } for the current user (from the X-User-Id header). Each item needs id, title, updated_at, and owner name. Items in "shared" also need the current user's role ("viewer" or "editor"). Sort both lists by updated_at, newest first.
2. POST /api/documents/{id}/share, owner only. Payload { "email": "...", "role": "viewer" | "editor" }. Unknown email gives 404 with a clear message. Sharing with the owner gives 400. If the person already has access, update their role instead of erroring. Non-owner gets 403.
3. GET /api/documents/{id}/access returns the owner plus everyone the document is shared with, including roles. Owner only.
4. DELETE /api/documents/{id}, owner only.
5. Add pytest tests for: owned vs shared listing, the share endpoint (success, unknown email, non-owner 403, owner-self 400, role update), and that a viewer sees the document after being shared.

Frontend:
1. Dashboard.jsx shows two sections, "My documents" and "Shared with me". Each row shows title, last updated, and for shared items the owner and a Viewer or Editor badge. Clicking a row opens it. Keep the New document button. Show a simple empty state for each section.
2. ShareModal.jsx, opened from a Share button on the document page. The button is visible to the owner only. Fields: email and role dropdown. Show the current access list from the access endpoint and show clear success and error messages. Pressing Share again with the same email updates the role.
3. Delete button on owned documents, with a confirmation.
4. Handle loading and error states.

Keep it simple, one clear job per file, no new abstraction layers. Run the backend tests and the frontend build, then give me manual verification steps: Alice shares a document with Bob as a viewer, Bob can open it but not edit, then Alice changes Bob to editor and Bob can edit and save.
```


## Key Prompt 5: Phase 4, file upload

```
Phase 3 is verified and working. Now implement Phase 4: file upload.

Backend:
1. POST /api/documents/import accepts multipart/form-data with one file. Only .txt and .md files are allowed. Check the extension and reject anything else with a 400 and a clear message.
2. Limit the file size to 1 MB. Larger files get a 413 with a clear message. Empty files get a 400.
3. Read the file as UTF-8 text. If it can't be decoded, return a 400 with a clear message.
4. Use the filename without its extension as the document title.
5. Convert the text into TipTap JSON. For .txt, each non-empty line becomes a paragraph, and blank lines separate paragraphs. For .md, convert headings (#, ##, ###) into heading nodes, "- " or "* " lines into bullet lists, numbered lines into ordered lists, and everything else into paragraphs. Keep this simple, and do not add a markdown library. Bold and italic inside markdown can stay as plain text.
6. The new document is owned by the current user (X-User-Id header). Return the new document in the same shape as the create endpoint.
7. Add pytest tests for: a successful .txt import, a successful .md import with a heading and a list, a rejected file type, an empty file, and an oversized file.

Frontend:
1. FileUpload.jsx: an "Import file" button on the Dashboard with a file picker restricted to .txt and .md. Show the supported types and the 1 MB limit next to the button, so it is clear in the UI.
2. After a successful upload, open the new document in the editor.
3. Show clear error messages from the backend, and a loading state while uploading.

Keep it simple, one clear job per file, no new abstraction layers. Run the backend tests and the frontend build, then give me manual verification steps: create a small .md file with a heading, a bullet list and a paragraph, import it, and confirm it opens as an editable document with formatting intact.
```


## Key Prompt 6: Phase 4b, add .docx import

```
Phase 4 file upload works for .txt and .md. Now extend POST /api/documents/import to also accept .docx files.

Backend:
1. Add the mammoth library with uv add mammoth, and regenerate requirements.txt.
2. Accept .docx in the extension check. Keep the same limits: 1 MB maximum (413), empty file (400), and a clear 400 for any other file type. Update the error message to list .txt, .md and .docx.
3. For .docx, read the file bytes and convert them to HTML with mammoth. Then convert that HTML into TipTap JSON. Support headings (h1 to h3), paragraphs, bold, italic, underline, bullet lists and numbered lists. Use a small standard-library HTML parser. Do not add other libraries. Anything unsupported falls back to plain paragraph text.
4. If mammoth fails or the file is corrupt, return a 400 with a clear message, not a 500.
5. Title is the filename without its extension, as before.
6. Add pytest tests: a valid .docx import (generate a small .docx in the test, using python-docx as a dev dependency only if needed, otherwise use a fixture), a corrupt .docx file returning 400, and confirm .txt and .md still work.

Frontend:
1. Update the file picker to accept .txt, .md and .docx.
2. Update the visible hint next to the Import file button to say ".txt, .md or .docx, max 1 MB".

Keep it simple, one clear job per file, no new abstraction layers. Run the backend tests and the frontend build, then give me manual verification steps: create a small Word file with a heading, bold text and a bullet list, import it, and confirm it opens as an editable document with formatting intact.
```




## Key Prompt 7: Phase 5, export to PDF, Word and text (optional stretch)

```
Phase 4 is verified, including .txt, .md and .docx import. Now add an Export feature as the one small optional enhancement.

Backend:
1. Add GET /api/documents/{id}/export?format=pdf|docx|txt. Same permissions as reading the document: owner, editor and viewer can export. No access gives 403, unknown id gives 404, an unsupported format gives 400 with a clear message.
2. Convert the stored TipTap JSON into each format. Support headings (h1 to h3), paragraphs, bold, italic, underline, bullet lists and numbered lists. Anything unsupported falls back to plain text.
   • txt: plain text, with a "-" prefix for bullets and "1." numbering for ordered lists.
   • docx: use python-docx. Use real Word heading styles and list styles, and bold, italic and underline runs.
   • pdf: use reportlab (pure Python, no system dependencies, so it works on Render's free tier). Use paragraph styles for headings, and bullet and numbered lists.
3. Return the file with the right content type and a Content-Disposition attachment header. The filename is the document title, cleaned of unsafe characters, with the correct extension.
4. Add the new libraries with uv add and regenerate requirements.txt. Do not add any other libraries.
5. Add pytest tests: each of the three formats returns 200 with the right content type and a non-empty body, a user with no access gets 403, and an invalid format gets 400.

Frontend:
1. Add an Export dropdown or button group on the document page with three options: PDF, Word and Text. Visible to anyone who can open the document, including viewers.
2. The download must include the X-User-Id header, so fetch the file as a blob with the existing API client and trigger the download from it. Do not use a plain link.
3. Show a loading state and a clear error message if the export fails.

Keep it simple, one clear job per file (put the converters in one new file, for example exporters.py), no new abstraction layers. Run the backend tests and the frontend build, then give me manual verification steps: create a document with a heading, bold text and a bullet list, export it in all three formats, and open each file to confirm the formatting.
```




## Key Prompt 8: Font choice (three fonts)

```
The export feature is verified. Now add a small font choice to the editor. Keep it deliberately limited to three fonts.

Frontend:
1. Add the @tiptap/extension-text-style and @tiptap/extension-font-family packages and register them in the editor.
2. Add a font dropdown to the toolbar with exactly three options: Sans (default), Serif and Monospace. Use safe system font stacks, with no web font downloads. Selecting a font applies it to the selected text. The dropdown shows the font at the cursor.
3. The dropdown is hidden for viewers, the same as the rest of the toolbar.

Backend:
1. Make sure the stored TipTap JSON keeps the font marks. No schema change should be needed.
2. In exporters.py, map the three fonts to built-in fonts so they work without extra files:
   • PDF (reportlab): Sans to Helvetica, Serif to Times-Roman, Monospace to Courier. Keep bold and italic working for each font family.
   • Word (python-docx): set the run font name to Arial, Times New Roman and Courier New.
   • Text export ignores fonts.
3. In the .docx import, if a run uses a font that matches one of the three, keep it as that font. Anything else falls back to Sans.

Do not add any other libraries, and do not add font sizes, colors, images or alignment. Update the tests: export still returns 200 for all three formats on a document that uses all three fonts. Run the backend tests and the frontend build, then give me manual verification steps: apply each font to a line, refresh to check it persists, and export to PDF and Word to confirm the fonts show up.
```


## Key Prompt 9: Images, alignment and line spacing

```
Fonts are verified. Now improve editor and import fidelity: images, text alignment and line spacing. Keep it simple and do not break existing tests.

Frontend (editor):
1. Add @tiptap/extension-image and @tiptap/extension-text-align. Register TextAlign for headings and paragraphs with left, center, right and justify.
2. Toolbar: add four alignment buttons, and an "Image" button that lets the user pick a PNG or JPEG file (max 1 MB), reads it as a base64 data URL and inserts it. Show a clear error for other types or larger files. Do not add a separate image upload endpoint or file storage.
3. Add a line spacing dropdown (1.0, 1.5, 2.0) applied to the current paragraph, stored as an attribute in the TipTap JSON. Use a small custom extension, with no new libraries.
4. Hide all of these controls for viewers, the same as the rest of the toolbar. Images must display with max-width 100%.

Backend:
1. The stored TipTap JSON must keep image, alignment and line spacing attributes. Raise the allowed document size if the current limit would reject a 1 MB image.
2. .docx import (mammoth): convert embedded images into base64 data URLs using mammoth's image conversion, and map them to TipTap image nodes. Keep paragraph alignment where mammoth exposes it. For numbered lists, keep numbering continuous across the document instead of restarting at 1 for each block.
3. Exports: Word (python-docx) and PDF (reportlab) must include images decoded from the data URLs, scaled to fit the page width, plus paragraph alignment and line spacing. Text export ignores them.
4. If an image can't be decoded, skip it and keep exporting. Never return a 500.

Do not add other libraries. Update tests: an image node survives save and reload, export returns 200 for a document containing an image, alignment and spacing, and a docx import with an image returns an image node. Run the backend tests and the frontend build, then give me manual verification steps: insert an image, align text, change spacing, refresh to check it persists, export to PDF and Word, and import a .docx that has an image, alignment and spacing to confirm they are preserved.
   ```

## Key Prompt 10: Fix list fidelity in .docx import

```
The .docx import still handles lists poorly. Numbered and bulleted lists in imported Word files do not match the original: numbering restarts or is wrong, and bullets are not preserved. Fix this, and keep the fix small.

Backend (.docx import only):
1. Reproduce the problem first. Using a small .docx fixture with a numbered list (1, 2, 3), a bulleted list, and a numbered list that continues after a paragraph, import it and show me the TipTap JSON you get.
2. Fix the import so that: bulleted lists import as bulletList, numbered lists import as orderedList with items in the original order, and a numbered list that continues after other content keeps counting from where it left off (use the "start" attribute on orderedList). Consecutive items of the same list must be one list, not several.
3. If mammoth's HTML output loses the numbering information, read the list structure from the .docx itself (numbering.xml and each paragraph's numPr) using only the standard library zipfile and xml parsing, and map it to the right list type and start number. Do not add any other libraries.
4. Nested lists: support at least two levels if it is simple. Otherwise flatten them, and tell me clearly which you did.
5. Anything unsupported falls back to paragraph text. Never return a 500 on a bad file.
6. Add pytest tests: bullets stay bullets, numbering is continuous and in order, a numbered list after a paragraph continues with the right start number, and a corrupt file still returns 400.
7. Check that the editor's ordered list honours the start attribute, and fix that on the frontend if not.

Do not touch any other feature. Run the backend tests and the frontend build, then give me manual verification steps: import a Word file with numbered and bulleted lists and confirm they match the original.
```


## Key Prompt 11: List styles in .docx import, and UI/UX polish

```
Two small tasks, in this order. Do not break existing features, and keep every change simple.

Task A: list style fidelity in the .docx import and the editor.
1. Read each list's numbering format from the .docx itself (word/numbering.xml, w:numFmt for the list level), using only the standard library, no new libraries.
2. Support these ordered formats: decimal (1, 2, 3), lowerRoman (i, ii, iii), upperRoman (I, II, III), lowerLetter (a, b, c) and upperLetter (A, B, C). Store the format as a "listStyle" attribute on the orderedList node, together with the existing "start" attribute.
3. In the editor, render orderedList with the matching CSS list-style-type, and add a small style dropdown to the toolbar (hidden for viewers) for numbered lists: 1, i, I, a, A.
4. Bullet lists: support three bullet styles, disc, circle and square. Store them as a "bulletStyle" attribute on bulletList, use nested levels to cycle through them by default, and add the same kind of dropdown.
5. Exports: Word (python-docx) and PDF (reportlab) should use the matching numbering format where simple. If a format is not supported in an export, fall back to decimal. Text export stays the same.
6. Anything unrecognised falls back to decimal and disc. Never return a 500 on a bad file.
7. Add tests: an imported lowerRoman list keeps listStyle and start, a lowerLetter list keeps its format, and a corrupt file still returns 400.

Task B: UI and UX polish, professional and natural.
1. Style direction: plain, calm and professional, like a well-made internal tool. No gradients, no glassmorphism, no heavy shadows, no emoji in the UI, no oversized rounded corners, no decorative animations.
2. Use a restrained palette: white and light grey backgrounds, one muted accent colour for primary actions, dark grey text, and a thin 1px border colour. Use the system font stack.
3. Navbar: simple, with the product name on the left and the user switcher on the right. Dashboard: a clean two-section layout with a table style list (title, owner, last updated, role), tidy spacing, and clear empty states.
4. Editor page: a tidy toolbar with grouped buttons separated by thin dividers, the active formatting state highlighted, a clear title field, a quiet save status, and a comfortable page width with readable line spacing.
5. Make all buttons, dropdowns and inputs consistent in size, spacing and hover and focus states. Make sure error and success messages are clear but plain.
6. Do not change any backend behaviour in Task B, and do not add any UI libraries. Plain CSS only.

Run the backend tests and the frontend build, then give me manual verification steps: import a .docx with Roman numeral and lettered lists, change list styles in the editor, export to Word and PDF, and walk through the dashboard and editor to check the new look.
```

## Key Prompt 12: UI polish (visual redesign) and UX additions

```
Polish only the visual design of the Dashboard and Editor pages. Do not change any functionality, routes, or data. This is CSS and markup structure only.

Direction: a premium, modern SaaS tool (think Linear, Notion, or Vercel's dashboard), not a plain admin table.

1. Dashboard:
   - Give the page a max-width content container, centered, with generous side padding (not edge-to-edge).
   - Replace the flat bordered table with cards or rows that have subtle hover states (light background change), a touch of border-radius (6-8px), and a soft 1px border in a light grey, not a heavy rule.
   - Give the title column more visual weight (medium font-weight) and truncate very long filenames with an ellipsis and a tooltip showing the full name on hover.
   - Role badges: use soft pill backgrounds with a tinted background matching their meaning (owner = neutral grey, editor = soft green, viewer = soft blue), not just an outline.
   - Buttons: "New document" as a solid primary button in a single accent color (e.g. a deep indigo or slate), "Import file" as a secondary/outline button. Consistent height and padding on both.
   - Add subtle section spacing between "My documents" and "Shared with me", with a light divider or extra margin.

2. Navbar: slightly taller, a subtle bottom border or shadow, the product name in medium-bold, the user switcher styled as a clean dropdown with a small chevron icon.

3. Editor page: toolbar buttons grouped with small gaps, active state shown as a light filled background on the icon/button (not just a border), consistent icon sizing, comfortable padding around the content area, and a slightly constrained reading width for the document body (not full browser width).

4. Typography: use a modern system font stack (e.g. -apple-system, Inter fallback to sans-serif), slightly tighter letter-spacing on headings, and consistent font sizes (a small type scale: 12/14/16/20/24px).

5. Color: one accent color used sparingly for primary actions and active states only. Neutral grays for everything else. White background, very light grey (#f8f9fa-ish) for secondary surfaces.

Keep all existing tests passing (no backend changes needed). Run the frontend build and confirm it succeeds. Tell me what changed, file by file.
```

Follow-up message, sent to Hydrogen in the same session:

```
One addition to the UI polish. Also make sure every page has a clear loading state, a plain error message, and a helpful empty state with a next-step hint (for example, "No documents yet. Create one or import a file."), and that nothing shifts position while content loads. Keep it CSS and markup only, with no behaviour changes, and rerun the frontend build.
```

## Key Prompt 13: Final pre-deployment audit

```
Do a final audit of the whole project before deployment. This is a read-and-verify task. Do not change any code, and do not fix anything yet. Report only.

Check each item and mark it PASS, PARTIAL or FAIL, with one line of evidence (a file name, a test name or a command result):

Core requirements from the assignment:
1. Create, rename, edit, save and reopen documents.
2. Rich text: bold, italic, underline, headings, bulleted and numbered lists, and that formatting persists after refresh.
3. File upload: .txt, .md and .docx import creates an editable document, and the supported types and size limit are stated in the UI.
4. Sharing: an owner, access by email, viewer and editor roles, and a clear split between owned and shared documents.
5. Persistence: documents and sharing data survive a server restart.
6. Validation and error handling: bad file types, empty and oversized files, no-access, missing documents, unknown share email, corrupt files.
7. At least one meaningful automated test.

Extras we built:
8. Auto-save with its status, export to PDF, Word and text, three fonts, images, alignment, line spacing, list styles.

Deployment readiness:
9. Is DATABASE_URL read from the environment, with SQLite as the local fallback?
10. Do CORS and VITE_API_URL come from environment variables?
11. Does requirements.txt include every library the backend imports?
12. Are there any hard-coded secrets or localhost URLs, and is .gitignore correct?

Then do these:
- Run the full backend test suite and the frontend build, and show the results.
- List every known limitation or bug you can find, honestly, even small ones.
- List anything in the code that looks unfinished: TODOs, dead code, unused files.
- Give me a ranked list of the top 5 things to fix before deploying, with a time estimate for each.

Be strict. If you are not sure something works, mark it PARTIAL and say why.
```

## Key Prompt 14: Audit fixes and deployment preparation

```
Final pass before deployment. Do the audit fixes and the deployment prep together. Do not change any features, and do not touch the UI styling.

Cleanup:
1. Add a root .gitignore covering .venv, node_modules, dist, __pycache__, .pytest_cache, *.db, .env and other local files. Never commit a real .env.
2. Delete the unused Vite template files: frontend/src/App.css, frontend/src/assets/hero.png, react.svg and vite.svg, and the default frontend/README.md. Delete the stray folder or file named "1." in the project root. Leave log.md and prompts.md alone.
3. Search the code for hard-coded secrets, connection strings, or localhost URLs that would break in production. Fix them.

Auto-save fix:
4. In DocumentPage.jsx, flush the pending debounced save when the user navigates away or the page unmounts, so the last second of typing is never lost. Do not send overlapping saves.

Backend deployment (Render):
5. Make DATABASE_URL work with Neon Postgres, with the right SQLAlchemy driver prefix. Keep SQLite as the local default when it is not set.
6. Create tables and seed Alice, Bob and Charlie on startup only if they do not already exist, so a restart never duplicates data.
7. CORS must allow the origins in FRONTEND_URL (comma separated) plus localhost for dev.
8. Add GET /api/health returning {"status": "ok"}.
9. Create render.yaml, or document the settings: root directory backend, build command "pip install -r requirements.txt", start command "uvicorn app.main:app --host 0.0.0.0 --port $PORT". Confirm requirements.txt includes every imported library.
10. Create backend/.env.example with fake values for DATABASE_URL and FRONTEND_URL.

Frontend deployment (Vercel):
11. VITE_API_URL comes from the environment. Create frontend/.env.example with a fake value.
12. Add frontend/vercel.json with a rewrite so that direct visits to /document/:id load the app instead of a 404.

Run the backend tests and the frontend build. Then give me a short numbered checklist of exactly what to type or click on Neon, Render and Vercel, in order, including which environment variables to set on each and where to get their values.
```

