# Session Context

## Project Direction

This repository is a migration of the v1 Dash self-learning data agent. The v1 implementation remains in `v1-project` for reference only. New implementation files must be created at the repository root and must not be added to or modified inside `v1-project`.

The business data remains unchanged and is always sourced from:

```text
SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL
```

This is the TPC-DS SF100TCL benchmark dataset. The application queries the existing Snowflake data; it does not copy or replace the dataset.

## V1 System Studied

The v1 system is a Streamlit/LangGraph natural-language data agent.

Main v1 flow:

```text
User message
  -> intent_classifier
  -> context_retrieval
  -> analyst or engineer
  -> sql_validator
  -> executor
  -> interpreter
  -> learning_evaluator
```

General messages and feedback are handled by `leader`. The analyst path has a maximum of three SQL retries.

V1 technologies:

- LangGraph orchestration
- Azure OpenAI for intent, SQL generation, interpretation, and responses
- Qdrant plus Azure embeddings for knowledge and learning retrieval
- Snowflake for TPC-DS query execution
- Streamlit frontend
- Plotly charts

V1 ontology approach:

- No RDF, OWL, or graph database
- Table metadata stored in `v1-project/knowledge/tables/*.json`
- Business metrics, gotchas, and join patterns in `knowledge/business/rules.json`
- Snowflake performance rules in `knowledge/business/snowflake_best_practices.json`
- Validated SQL examples in `knowledge/queries/*.sql`
- Local schema cache in `schema_cache.json`

Important v1 gaps identified:

- `cost_estimate` existed but was not enforced.
- The configured 10 GB threshold was not connected to execution.
- SQL validation was regex-based.
- Engineer DDL bypassed the validator.
- Successful-query learning candidates were not persisted.
- Snowflake statement timeout was missing.
- Documentation sometimes said ChromaDB while the code used Qdrant.
- The setup script used a large warehouse, disabled the resource monitor, contained a plaintext password, and granted multiple roles to one user.

## Target Architecture

The new system replaces LangGraph with a deterministic FastAPI orchestration layer, but keeps the TPC-DS source and the same safety principles (validate before execute, gate on cost):

```text
React frontend (session-aware)
  -> FastAPI backend
  -> Bedrock embeddings + Qdrant retrieval (knowledge context)
  -> Cortex Analyst (SQL generation, grounded with retrieved context)
  -> SQL validator
  -> EXPLAIN cost gate
  -> controlled Snowflake execution
  -> Snowflake-backed chat history persistence
  -> frontend rendering
```

LangGraph was not carried over. The backend is a plain FastAPI service with a
single `ChatService` orchestrator instead of a graph of nodes.

Target Snowflake layout:

```text
Data source:
  SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL

Metadata database:
  SUPPLY_CHAIN_ONTOLOGY_METADATA

Metadata schemas:
  DASH
  KNOWLEDGE

Verified semantic view:
  SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE
```

The semantic view stores governed metadata and references the shared TPC-DS tables. It does not copy the source data.

## Snowflake Objects Created

The following Phase 0 work was completed in Snowflake:

- Confirmed account identifier and region.
- Confirmed access to `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL`.
- Confirmed `DATE_DIM` and `STORE_SALES` columns.
- Ran a read-only 2001 revenue smoke test.
- Created `SUPPLY_CHAIN_ONTOLOGY_METADATA`.
- Created the `DASH` schema.
- Created `RETAIL_SALES_SPIKE` semantic view.

Successful source smoke-test result:

```text
D_YEAR: 2001
TOTAL_STORE_REVENUE: 102169875563166.94
```

The semantic view generated SQL successfully for:

```text
What was total store revenue for 2001?
```

The generated SQL used the semantic view and the `total_revenue` metric grouped by `date_dim.year`.

The account is in region:

```text
AWS_AP_SOUTHEAST_7
```

The Cortex REST host configured for the account is based on:

```text
LMGENYD-NH51059.snowflakecomputing.com
```

Do not store passwords, PATs, or private keys in this document.

## Repository Branch Structure

Work is organized into stacked component branches instead of one large commit,
so each piece can be reviewed and merged to production independently:

```text
main
 |- feature/snowflake-infrastructure   Snowflake bootstrap SQL scripts
 |    `- feature/backend-core          full FastAPI backend
 |         `- feature/docs-and-config  ingestion fixes, chat schema, ontology
 |                                     corpus, README, this file
 `- feature/frontend                   independent React/Vite app
```

Each branch was verified independently: `feature/snowflake-infrastructure` and
`feature/backend-core` compile and wire correctly (`ChatService` instantiates),
`feature/frontend` builds with `npm run build`, and none of them include any
diff under `v1-project`. Merge to production in the order listed above.

## Implemented Root Files

### Backend

- `backend/__init__.py`
- `backend/config.py`
- `backend/cortex_analyst.py`
- `backend/sql_guard.py`
- `backend/cost_gate.py`
- `backend/snowflake.py`
- `backend/knowledge_retrieval.py` — Bedrock embeddings + Qdrant retrieval
- `backend/chat_store.py` — Snowflake-backed chat session persistence
- `backend/schemas.py`
- `backend/service.py`
- `backend/main.py`

### Frontend

- `frontend/package.json`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `frontend/index.html`
- `frontend/src/main.tsx`
- `frontend/src/App.tsx` — includes session history, `localStorage` session id, and a "New chat" control
- `frontend/src/styles.css`
- `frontend/src/vite-env.d.ts`

### Snowflake and setup scripts

- `scripts/create_metadata_database.sql`
- `scripts/semantic_view_spike.sql`
- `scripts/cortex_setup.sql`
- `scripts/knowledge_setup.sql`
- `scripts/cortex_search_setup.sql` — optional, skipped on trial accounts
- `scripts/chat_history_setup.sql` — chat session/message persistence schema
- `scripts/setup_new_account.sql`
- `scripts/load_knowledge.py` — loads ontology docs into Snowflake `KNOWLEDGE.DOCS`
- `scripts/load_knowledge_qdrant.py` — the actively used ingestion path: embeds the ontology corpus with Bedrock and indexes it into Qdrant
- `scripts/requirements-ingestion.txt`
- `knowledge/` — root-level TPC-DS ontology corpus (tables, business rules, validated queries)

### Configuration and documentation

- `.env.example`
- `.gitignore`
- `requirements.txt`
- `README.md`
- `SESSION_CONTEXT.md`

## Implemented Backend Behavior

### Cortex Analyst client

`backend/cortex_analyst.py`:

- Calls the Cortex Analyst REST API.
- Uses the configured semantic view.
- Keeps the bearer token backend-only.
- Extracts Analyst text and generated SQL.
- Handles HTTP, network, empty-question, and invalid-JSON errors.

### SQL safety

`backend/sql_guard.py`:

- Allows exactly one statement.
- Allows only `SELECT` or `WITH` statements.
- Blocks DDL and DML operations.
- Ignores forbidden keywords inside SQL comments.
- Adds `LIMIT 1000` when a query has no limit.
- Warns when `SELECT *` is present.

### Cost gate

`backend/cost_gate.py`:

- Reads common `bytesAssigned` values from nested Snowflake explain plans.
- Uses a 10 GB default threshold.
- Approves queries at or below the threshold.
- Blocks queries over the threshold.
- Fails closed when no scan estimate is available.

### Snowflake execution

`backend/snowflake.py`:

- Uses the Snowflake Python connector.
- Targets `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL`.
- Adds query tags.
- Adds a 120-second statement timeout.
- Uses cached results where available.
- Caps result rows.
- Separates explain and execution operations.

### Knowledge retrieval

`backend/knowledge_retrieval.py`:

- Embeds text with Amazon Bedrock (`amazon.titan-embed-text-v2:0`, 1024 dimensions).
- Stores and searches vectors in Qdrant (local file-based store or Qdrant Cloud, selected by `QDRANT_URL`/`QDRANT_API_KEY`).
- This is the active retrieval path for this project. Cortex Search was evaluated but is unavailable on the current trial Snowflake account (`EMBED_TEXT_1024` is not entitled), so `scripts/cortex_search_setup.sql` is not run.
- Failures raise `KnowledgeUnavailable`, which the service layer catches so retrieval problems degrade gracefully instead of breaking chat.

### Chat history persistence

`backend/chat_store.py`:

- Persists every user question and assistant response to Snowflake (`SUPPLY_CHAIN_ONTOLOGY_METADATA.APP.SESSIONS` / `MESSAGES`), reusing the same Snowflake credentials as query execution.
- `ChatService` calls this on every turn; failures are caught broadly (not just missing credentials) and logged, never breaking the chat response.
- `GET /api/sessions/{id}/history` and `DELETE /api/sessions/{id}` return a clean `503` (not a stack trace) when Snowflake is unreachable.

### FastAPI

`backend/main.py` exposes:

```text
GET    /api/health
POST   /api/chat
GET    /api/sessions/{session_id}/history
DELETE /api/sessions/{session_id}
```

The chat service (`ChatService` in `backend/service.py`):

1. Persists the incoming user message (best-effort).
2. Retrieves relevant knowledge documents via Bedrock/Qdrant and passes them as context.
3. Calls Cortex Analyst with that context.
4. Extracts generated SQL.
5. Validates it.
6. Attempts an explain/cost estimate when Snowflake execution is configured.
7. Returns approval-required status for over-threshold queries.
8. Executes only approved SQL.
9. Persists the assistant response (best-effort).
10. Returns structured SQL, validation, cost, and result data.

## Implemented Frontend Behavior

The Vite React frontend provides:

- Natural-language question input
- Starter question suggestions
- Cortex/semantic-view status indicators
- Loading state
- Error state
- Validation warnings
- Cost estimate and approval status
- Validated SQL disclosure
- Tabular result rendering
- Responsive desktop/mobile layout
- Snowflake/TPC-DS metadata display
- Persistent session id stored in `localStorage`, restored on page load
- Full conversation history rendered as a running list of turns (not just the last answer)
- "New chat" control that starts a fresh session

The frontend is intentionally root-level and does not depend on Streamlit.

## Snowflake Setup Flow

The intended Snowflake setup order is:

1. Run `scripts/create_metadata_database.sql` as a role with `CREATE DATABASE` permission.
2. Run `scripts/semantic_view_spike.sql` to create the `DASH` schema and Phase 0 semantic view.
3. Run `scripts/cortex_setup.sql` as `ACCOUNTADMIN` to create the application role and small execution warehouse.
4. Run `scripts/knowledge_setup.sql` to create ontology document and learning tables.
5. Skip `scripts/cortex_search_setup.sql` on a trial account (`EMBED_TEXT_1024` is not entitled). Use the Bedrock/Qdrant path instead.
6. Run `scripts/chat_history_setup.sql` to create the `APP.SESSIONS` / `APP.MESSAGES` chat persistence tables.
7. Configure local `.env` values, including `AWS_REGION`, `BEDROCK_EMBEDDING_MODEL`, and `QDRANT_URL`/`QDRANT_API_KEY` (or `QDRANT_LOCAL_PATH`).
8. Run `python scripts/load_knowledge.py` to load ontology documents into Snowflake `KNOWLEDGE.DOCS` (metadata only, not used for retrieval on this account).
9. Run `python scripts/load_knowledge_qdrant.py` to embed the ontology corpus with Bedrock and index it into Qdrant — this is the retrieval path actually used by the backend.

For a deleted or replaced Snowflake account, the same setup is available as a
single idempotent bootstrap script: `scripts/setup_new_account.sql`.

Application role:

```text
SUPPLY_CHAIN_ONTOLOGY_APP
```

Application warehouse:

```text
SUPPLY_CHAIN_ONTOLOGY_WH
```

Search refresh warehouse:

```text
SUPPLY_CHAIN_ONTOLOGY_SEARCH_WH
```

The setup scripts contain no passwords, access tokens, or private keys.

Cortex Search is optional. Trial accounts may reject the required embedding
function with `AI function EMBED_TEXT_1024 is not available for trial accounts`.
In that case, keep the semantic view and knowledge tables, skip Search, and
enable it later after the account supports embeddings.

For trial accounts, the retrieval fallback is Amazon Bedrock
`amazon.titan-embed-text-v2:0` plus Qdrant. Bedrock creates 1024-dimensional
vectors, Qdrant stores them, and the top documents are passed to Cortex
Analyst. Embeddings are not stored in Snowflake. Use
`scripts/load_knowledge_qdrant.py` for this path.

## Local Environment Configuration

`.env` is ignored by Git. `.env.example` contains the expected keys:

```env
SNOWFLAKE_ACCOUNT=
CORTEX_TOKEN=
CORTEX_ANALYST_URL=
CORTEX_SEMANTIC_VIEW=SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE
MAX_RESULT_ROWS=1000
SNOWFLAKE_USER=
SNOWFLAKE_PASSWORD=
SNOWFLAKE_WAREHOUSE=SUPPLY_CHAIN_ONTOLOGY_WH
SNOWFLAKE_ROLE=SUPPLY_CHAIN_ONTOLOGY_APP
COST_BYTES_THRESHOLD=10737418240
```

The Cortex token and Snowflake password are different credentials. Existing Snowflake passwords cannot be viewed; they must be reset or replaced with service-user/OAuth/key-pair authentication.

## Successful Validation Already Completed

Backend:

- Python compilation passed.
- SQL guard tests passed.
- Cost gate tests passed.
- FastAPI health endpoint returned HTTP 200.
- Cortex configuration was detected.
- Live `/api/chat` request called Cortex successfully.
- Live chat response returned Analyst text and SQL.
- Generated SQL was validated and received `LIMIT 1000`.

Frontend:

- `npm install` completed.
- TypeScript compilation passed.
- Vite production build passed.
- Vite dev server served the application with HTTP 200.

Snowflake/Cortex:

- Source database access verified.
- Metadata database created.
- Semantic view created.
- Cortex Analyst request succeeded.
- The semantic view returned the expected total-revenue query shape.

Bedrock/Qdrant retrieval:

- Bedrock `InvokeModel` succeeded for `amazon.titan-embed-text-v2:0` (after an AWS account-verification hold cleared).
- All 54 ontology documents were embedded and indexed into Qdrant Cloud.
- A live retrieval query ("What is total revenue for store sales?") returned correctly ranked, relevant documents.
- Retrieved context was confirmed wired into `ChatService` before the Cortex Analyst call.

Chat history persistence:

- `GET /api/sessions/{id}/history` returns a clean `503` (not a stack trace) when Snowflake is unreachable — verified via FastAPI `TestClient` with `raise_server_exceptions=False`.
- Verified that a Snowflake connector error (not just missing credentials) is caught broadly in both the persistence helpers and the endpoints, after finding and fixing a real bug where only `ChatStoreUnavailable` was caught.

## Remaining Work

### High priority

- Verify live Snowflake SQL *execution* end-to-end (only generation/validation has been confirmed so far; `SnowflakeExecutor.execute` itself is still unverified against a live warehouse).
- Add retrieval quality evaluation and conversation-aware (multi-turn) knowledge retrieval.
- Add result interpretation and chart configuration generation.
- Add chart rendering in React, preserving the v1 Plotly chart contract.
- Add an approval endpoint/flow for queries blocked by the cost gate.
- Bound conversation history length sent to Cortex Analyst as sessions grow.
- Decide whether to revisit Cortex Search once the Snowflake account supports embeddings, or standardize on Bedrock/Qdrant long-term.

### Safety and production readiness

- Use a dedicated service user instead of a personal user.
- Prefer key-pair or OAuth authentication for shared deployment.
- Add explicit CORS configuration per deployment environment.
- Add authentication and authorization at the application edge.
- Add request length, rate, concurrency, and history limits.
- Sanitize Snowflake errors before returning them to the browser.
- Add resource monitors and budget alerts.
- Verify explain-plan byte field shapes against real account plans.
- Add tests for prompt injection through knowledge documents.
- Apply Engineer-specific DDL validation before implementing write operations.

### Frontend parity

- Add status timeline for individual orchestration nodes.
- Add SQL history sidebar.
- Add clear-session control.
- Add feedback endpoint and UI.
- Add learning-saved indicator.
- Add admin-only knowledge reload control.
- Add charts and richer table controls.

### Optional later work

- Move intent classification, interpretation, leader responses, and engineering responses to Cortex REST Complete.
- Evaluate Cortex Agents after the semantic view, Search, cost gate, and execution path are stable.
- Decide whether LangGraph remains necessary after measuring Cortex Agents against the deterministic backend flow.

## Important Constraints

- Never modify `v1-project` unless explicitly requested.
- Never copy or mutate TPC-DS source data.
- Never expose `.env`, tokens, passwords, or private keys in logs or frontend code.
- Never execute browser-supplied SQL.
- Never bypass SQL validation or the cost gate.
- Never disable TLS certificate verification as a permanent fix.
