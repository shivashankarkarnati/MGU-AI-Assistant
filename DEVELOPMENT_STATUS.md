# Development status

## Real LLaMA/RAG integration

- Ollama 0.33.3 is installed. It initially could not start because the user-level `OLLAMA_MODELS` pointed to missing `D:\OllamaModels`. The user setting now points to `C:\Users\karna\.ollama\models`; the model cache is outside the OneDrive project.
- Downloaded and verified `llama3.2:latest` (about 2.0 GB). A direct `/api/generate` request returned HTTP 200 and a real generated response.
- FastAPI uses the configured Ollama URL/model, low-temperature generation, and an evidence-only prompt requiring each factual sentence to end with a source marker.
- Response validation strips unknown citation markers, removes uncited claims, only returns citations referenced by valid markers, and abstains when no valid citation remains. Returned citation IDs, locations, and evidence text come from retrieved database evidence.
- The React chat displays the generated answer and its document/version/page/section citation; expanding the citation displays the stored evidence text.

## Chatbot debugging verification — 2026-12-09

- Root causes fixed:
  - Date prompts did not clearly establish that a table row inherits its retrieved section heading. Semester context is now preserved on date evidence, the date prompt describes the heading/row relationship, and the semester-end-only constraint is not applied to examination-start questions.
  - The LLM sometimes abstained despite explicit date evidence or emitted an answer with a non-matching date. After a real model call, direct date answers are checked against the exact retrieved row and its semester/event scope; a semester-specific vacation is only grounded when matching semester context is retrieved from the same document page. A supported date is returned with the row's source marker only when the model answer does not match. Unsupported facts still abstain.
  - Citation validation split a sentence from a citation placed after its punctuation (for example, `...75 percent. [1]`) and could return the bare marker. Citation markers now remain attached to the preceding claim, and a bare marker is not accepted as an answer.
- Started Ollama 0.33.3 locally and confirmed `llama3.2:latest` was available. A real `/api/generate` arithmetic probe returned `4`; the real conversational probe returned a natural-language greeting.
- Started FastAPI on `127.0.0.1:8000` against a newly created disposable SQLite database. `/api/health` returned `status=ok`, Ollama URL `http://127.0.0.1:11434`, model `llama3.2`, and embedding model `sentence-transformers/all-MiniLM-L6-v2`.
- The complete backend suite: `python -m pytest -q` — **39 passed, 1 skipped**, with 53 existing AnyIO/SQLAlchemy deprecation warnings. The skipped case is the opt-in Almanac test when its PDF environment variable is not set.
- The opt-in real Almanac suite, with the supplied PDF path set: **1 passed**. It processed the PDF in an isolated database, tested all five dates through both `/api/admin/rag-test` and normal `/api/chat`, verified page/evidence IDs and exact evidence text, checked MBA-fee abstention, and checked that a deactivated document is no longer returned.
- Independent live API checks against the disposable FastAPI instance returned the following answers in both Admin RAG Testing and User Chat:
  - M.Ed. Semester I last date — `24 March 2027`, page 1, evidence 13: `Last day of Semester I: 24 March 2027`.
  - Semester I examinations begin — `25 March 2027`, page 1, evidence 14: `25 March 2027 onwards Semester End Examinations`.
  - Sankranthi vacation — `12-17 January 2027`, page 1, evidence 7: `January-2027 | 12-17 Sankranthi Vacation`.
  - Semester II summer vacation — `1-31 May 2027`, page 2, evidence 18: `May-2027 1-31 Summer Vacation`.
  - Semester II end — `17 September 2027`, page 2, evidence 27: `Last day of Semester II: 17 September 2027`.
- The MBA examination-fee question abstained with no citations. Normal chat returned actual Ollama answers for “Hello, how are you?” and “Explain artificial intelligence.”
- Browser checks against the disposable database: registered and signed in a normal user; both conversational messages rendered; signed in through the admin UI; uploaded and processed the actual Almanac; verified it stayed unpublished/inactive after upload; explicitly published then activated it; Admin RAG Testing returned `12-17 January 2027 [1]` with page 1 evidence; normal User Chat returned `17 September 2027 [1]` with page 2 evidence; and the unsupported MBA fee question abstained.
- Retrieval-policy tests verified that only processed, active, published, current documents with the configured embedding model and embedded evidence are searchable. The live test also verified deactivation removes a document from both retrieval interfaces.
- `npm run build` — passed. No frontend files or persistent application records were changed.

## Earlier integration verification

- `python -m pytest -q`: **14 passed**, including a live Ollama/FastAPI integration test that uploads, indexes, publishes, and activates a temporary synthetic TXT fixture, asks as a normal user, receives a generated `75 percent [1]` answer, and verifies that the citation's document and evidence IDs, text, and page match database rows.
- Browser verification exercised public registration, normal-user chat, generated answer display, and expanded supporting evidence against the same temporary fixture.
- The test fixture was explicitly marked synthetic and not official MGU policy; its database and uploaded file were removed after the browser check.
- `python -m compileall -q app tests`: passed.
- `npm run build`: passed.
- Citation-policy unit tests verify unknown markers and uncited claims are not presented as supported answers.

## Hybrid RAG + web search implementation

- Added three-route handling: ordinary conversation uses the configured LLaMA path; official MGU fact questions use published/active/current internal evidence only; university-profile questions retrieve internal evidence first and then may supplement it with fetched public web-page evidence.
- The web-search provider has been migrated from Brave Search to the official Tavily Search endpoint. It reads `TAVILY_API_KEY` from the protected backend environment file, sends bearer-authenticated requests, and requests Tavily's extracted `raw_content` rather than using snippets or Tavily-generated answers as evidence.
- The configured official/authoritative domain allowlist is sent to Tavily with restrictive matching and checked again against each returned HTTPS URL. Citation metadata retains source label, title, URL, retrieved content, and retrieval time. Tavily search results do not provide page-level evidence numbers, so external website citations have no page number.
- Added source-aware citations to normal chat and Admin RAG Testing, plus numeric cross-source conflict detection that abstains and cites both conflicting sources rather than silently selecting one.
- Provider failure or missing credentials is represented explicitly in the response. Hybrid requests without internal or fetched evidence abstain; when fetched-web search is unavailable but internal evidence exists, answers are limited to that internal evidence.
- Hardened network handling with bounded DNS resolution, bounded HTTP/page sizes, result limits, allowlist checks, and validation of provider response/config values.
- Added mocked Tavily API coverage in `backend/tests/test_hybrid_search.py`: **22 focused tests passed**. Tests verify official endpoint, bearer auth, restrictive domain filters, raw-content selection, official-source priority, URL allowlisting, missing-key behavior, timeout/API/rate-limit handling, conflicts, and both Admin RAG Testing and User Chat API paths.
- Complete backend suite after the provider migration: `python -m pytest -q` — **61 passed, 1 skipped**. The skipped case is the opt-in Almanac PDF test without its PDF environment variable. Existing AnyIO/SQLAlchemy deprecation warnings remain.
- Frontend production build: `npm run build` — passed.
- Real local Ollama conversational inference was run for “Hi, how are you?” and “Explain Python”; both returned natural-language answers. The test suite also passed its real Ollama RAG citation integration test.
- A Tavily key is present in the protected config, but no live Tavily request was made. Therefore live search results, current external MGU content, and browser behavior with live citations remain unverified. API tests use mocked provider responses and do not establish live provider behavior. Verify a real Tavily request in the configured application before relying on external hybrid answers.
- The frontend changes only add external-source labels and links to the existing citation displays; no chat or admin layout redesign was made.

## Persistent database inspection and migration

- Before migration, the SQLite database passed `PRAGMA integrity_check` and contained 5 users, 1 document, 1 evidence record, 3 conversations, 6 messages, and 6 audit rows.
- Created and verified a pre-migration SQLite backup at `C:\Users\karna\AppData\Local\MGU-Knowledge-Assistant\backups\mgu.db.pre-llm-rag-20261209.sqlite`.
- Dry-ran the migration against a copy first. Existing row IDs remained present and the copy passed integrity validation.
- Migrated the persistent database. Existing users, document/evidence, conversations, and messages were preserved (IDs: users 1-5, document/evidence 1, conversations 1-3, messages 1-6). Roles were canonicalized. The database passes integrity validation.
- Legacy default administrator credentials were replaced through explicit bootstrap. The rotated credential and random JWT secret are stored only in the ACL-restricted local config at `%LOCALAPPDATA%\MGU-Knowledge-Assistant\backend.env`; values were not displayed. Admin login using the local config was verified, and one-time bootstrap is now disabled.
- For safety, the legacy document remains in the database but is inactive, unpublished, and not current. It must be reviewed/reprocessed and explicitly published before retrieval.

## Remaining limitations

- The successful Almanac test validates this supplied PDF and these five questions; it does not establish accuracy for every university document or question.
- A labelled university question-and-evidence evaluation dataset is still unavailable; ranking quality and confidence calibration have not been evaluated.
- The user confirmed they will add official documents through the Admin Dashboard over time; the existing ingestion/publish/activate workflow is the intended route for those documents.
- The knowledge base remains SQLite-backed with application-side vector search, not a native ANN/pgvector index.
- The full backend test run reports 53 pytest/AnyIO and SQLAlchemy datetime deprecation warnings. These are unrelated to the chatbot fixes.
