# Supply Chain Ontology

## System Architecture

![Supply Chain Architecture](docs/architecture.png)

The diagram above details the end-to-end architecture of the **Supply Chain Ontology** platform — connecting natural language user intents to live enterprise data in Snowflake through semantic ontology mapping, vector RAG retrieval, and governed query execution.

---

### Key Application Features

1. **AI Chat & Natural Language Query Builder**  
   - Conversational AI powered by **Snowflake Cortex Analyst & Cortex Agent REST API**.
   - Accepts natural language supply chain questions (e.g. *"Show store return rates and sales trends for 2001"*).
   - Generates verified, read-only SQL queries over the `RETAIL_SALES_SPIKE` semantic view.
   - Interactive SQL preview, explanation modal, execution controls, and dynamic Recharts visualization.

2. **Executive KPI Dashboard**  
   - Real-time supply chain operational metrics overview.
   - Displays gross revenues across Store, Catalog, and Web channels alongside item count, store count, active customers, and active promotions.
   - Fast 1-click query execution shortcuts directly into AI Chat.

3. **Governed Analytics & Sampling Engine**  
   - Sub-second canonical metric generation over the **100 GB+** `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL` dataset.
   - Utilizes `TABLESAMPLE SYSTEM (1)` micro-partition block sampling (~1 GB scanned) for fast turnaround without warehouse timeouts.
   - Sum metrics are scaled by $\times 100$ while ratio metrics (profit margin, return rate) use sampling-invariant mathematical properties.
   - In-memory 1-hour server caching, auto-retry on cold-start timeouts, and granular status reporting.

---

### Core Architectural Layers

1. **Frontend Layer (`React` + `TypeScript` + `Vite` + `Recharts`)**
   - Single-page application presenting AI Chat, Executive Dashboard, and Governed Analytics.
   - Built-in query execution controls, prompt templates, sparklines, metric drilldown modals, and dark-mode glassmorphic styling.

2. **Knowledge Retrieval & Few-Shot RAG (`AWS Bedrock` + `Qdrant`)**
   - **Embedding Engine**: Uses Amazon Bedrock `amazon.titan-embed-text-v2:0` to convert user prompts into 1024-dimensional vector embeddings.
   - **Vector Database**: Queries local `.qdrant` (or Qdrant Cloud) vector index to retrieve domain ontology context and relevant few-shot SQL examples before invoking Cortex Analyst, maximizing translation accuracy.

3. **Backend Orchestration & Safety Layer (`FastAPI` + `Python`)**
   - **SQL Safety Guard & Cost Gater**: Inspects generated SQL for write safety (`SELECT` only), performs query cost estimation (`EXPLAIN` byte-scan), and enforces safety limits.
   - **Sampling & Fast Mode Router**: Manages TABLESAMPLE routing for ultra-fast iterative dashboard loads against massive fact tables (`STORE_SALES`, `STORE_RETURNS`, `CATALOG_SALES`, `WEB_SALES`, `INVENTORY`).
   - **Session & History Manager**: Manages session state and conversation memory.

4. **AI & Semantic Layer (`Snowflake Cortex Analyst / Agent`)**
   - **Cortex Analyst API**: Translates user intents into Snowflake SQL using the `SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE` semantic model.
   - Encapsulates multi-table joins across `STORE_SALES`, `STORE_RETURNS`, `ITEM`, `STORE`, `DATE_DIM`, `CUSTOMER`, `PROMOTION`, and `DEMOGRAPHICS`.

5. **Data Lake & Persistence Layer (`Snowflake Cloud`)**
   - **Data Lake**: Live, read-only queries against `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL`.
   - **Chat History & Metadata Store**: Asynchronously persists all chat sessions and messages in `SUPPLY_CHAIN_ONTOLOGY_METADATA.APP.SESSIONS` and `SUPPLY_CHAIN_ONTOLOGY_METADATA.APP.MESSAGES`.

---

This project keeps the source data in Snowflake's shared TPC-DS dataset:

```text
SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL
```

The application metadata is stored separately in:

```text
SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE
```

The original v1 implementation remains in [v1-project](v1-project) for reference. New application code belongs at the repository root.

## Snowflake Setup

You already verified access to `STORE_SALES` and `DATE_DIM`, and created the metadata database and semantic view.

### Fresh account rebuild

If the Snowflake account is recreated or deleted, run
[scripts/setup_new_account.sql](scripts/setup_new_account.sql) once as
`ACCOUNTADMIN`. It recreates the metadata database, `DASH` and `KNOWLEDGE`
schemas, semantic view, application role, XSMALL warehouses, knowledge tables,
grants, and Cortex Search services. It does not create a password or copy any
TPC-DS data.

Before running it, confirm the replacement account can see the shared source:

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE();
SHOW SCHEMAS IN DATABASE SNOWFLAKE_SAMPLE_DATA;
```

After the script succeeds, attach the application role to a dedicated backend
user using your organization's authentication process:

```sql
GRANT ROLE SUPPLY_CHAIN_ONTOLOGY_APP TO USER <BACKEND_SERVICE_USER>;
```

For a temporary local test, the role can be granted to an existing user, but a
dedicated service user is preferred.

### 1. Confirm the account

Run these statements in a Snowflake worksheet:

```sql
SELECT CURRENT_ACCOUNT(),
	   CURRENT_ORGANIZATION_NAME(),
	   CURRENT_ACCOUNT_NAME(),
	   CURRENT_REGION(),
	   CURRENT_ROLE();
```

Your current region is `AWS_AP_SOUTHEAST_7`.

### 2. Create the application role and grants

Run [scripts/cortex_setup.sql](scripts/cortex_setup.sql) as `ACCOUNTADMIN`. It creates the application role, a small warehouse for SQL execution, and the grants needed by the backend. It does not create credentials.

### 3. Create a backend token

For local development, create a Snowflake programmatic access token from the Snowsight user menu under **Preferences** or **Profile**, then **Programmatic access tokens**. Copy it once and keep it private.

Snowflake passwords cannot be viewed or recovered. If you use the current
`DEVANSHVASHIST` user locally, reset it in Snowsight under **Authentication**
or run the following as an administrator, replacing the placeholder locally:

```sql
ALTER USER DEVANSHVASHIST SET PASSWORD = '<NEW_LONG_RANDOM_PASSWORD>';
```

Do not put that password in a SQL file or commit it. Add it only to `.env`:

```env
SNOWFLAKE_USER=DEVANSHVASHIST
SNOWFLAKE_PASSWORD=<the-password-you-created>
```

For a shared deployment, create a separate service user and grant it
`SUPPLY_CHAIN_ONTOLOGY_APP`; do not use your personal account password.

For shared or production deployments, use OAuth or key-pair authentication instead of a personal token.
If the first request returns `390432: Network policy is required`, create a
narrow development network policy. Find the public IP used by your Snowflake
session:

```sql
SELECT CURRENT_IP_ADDRESS();
```

Then, as `ACCOUNTADMIN`, replace the placeholder with that IP and run:

```sql
CREATE NETWORK POLICY SUPPLY_CHAIN_ONTOLOGY_LOCAL_POLICY
	ALLOWED_IP_LIST = ('<YOUR_PUBLIC_IP>/32')
	COMMENT = 'Temporary narrow policy for local Cortex development.';

ALTER USER DEVANSHVASHIST
	SET NETWORK_POLICY = SUPPLY_CHAIN_ONTOLOGY_LOCAL_POLICY;
```

Do not use `0.0.0.0/0`. Home and office IPs can change, so update the policy
when your public IP changes. For production, assign a dedicated service user
and use an organization-managed network policy.

### 4. Configure the backend

Copy `.env.example` to `.env` and fill in the account and token. Keep `.env` local and never commit it.

Use the account host shown in Snowsight for `CORTEX_ANALYST_URL`. The endpoint path is:

```text
/api/v2/cortex/analyst/message
```

Example shape:

```text
CORTEX_ANALYST_URL=https://<your-snowflake-host>/api/v2/cortex/analyst/message
```

The semantic view must remain:

```text
SUPPLY_CHAIN_ONTOLOGY_METADATA.DASH.RETAIL_SALES_SPIKE
```

### 5. Verify Cortex availability

Run:

```sql
SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT;
SHOW CORTEX BASE MODELS;
```

Because this account is in `AWS_AP_SOUTHEAST_7`, Cortex Analyst may require cross-region inference. Do not enable that setting until your data-governance requirements allow inference outside the home region.

### 6. Load ontology metadata

Run these scripts in order as `ACCOUNTADMIN`:

1. [scripts/knowledge_setup.sql](scripts/knowledge_setup.sql)
2. Run [scripts/cortex_search_setup.sql](scripts/cortex_search_setup.sql) only if the account supports Cortex Search embeddings.

Then, from the repository root with `SNOWFLAKE_PASSWORD` in `.env`, run:

```powershell
python scripts/load_knowledge.py
```

This loads the v1 JSON and SQL knowledge into metadata tables only. It does
not copy or modify any rows in `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF100TCL`.

Trial accounts may reject Cortex Search with:

```text
AI function EMBED_TEXT_1024 is not available for trial accounts
```

That is an account entitlement limitation, not a problem with the ontology
tables or semantic view. Skip the Search script during trial development;
Cortex Analyst and the semantic view can still be used. Enable Search later by
running the script after embeddings are available.

### Trial retrieval path: Bedrock plus Qdrant

For trial development, use the v1-style retrieval path instead of Cortex
Search. Amazon Bedrock `amazon.titan-embed-text-v2:0` creates 1024-dimensional
embeddings, and Qdrant stores those vectors outside Snowflake. Cortex Analyst
continues to generate SQL from the semantic view.

Configure AWS access through the SDK credential chain or Codespaces secrets:

```text
AWS_ACCESS_KEY_ID
AWS_SECRET_ACCESS_KEY
AWS_SESSION_TOKEN (only for temporary credentials)
AWS_REGION
```

The IAM principal needs `bedrock:InvokeModel` for the Titan embedding model.

The separate Bedrock **Model access** page has been retired in newer console
experiences. You do not need to find or enable that page. Use the model ID
directly; if the account or region does not support it, the invocation will
return the specific entitlement error.

Test the model directly from Codespaces:

```powershell
python -c "import boto3; c=boto3.client('bedrock-runtime', region_name='us-east-1'); r=c.invoke_model(modelId='amazon.titan-embed-text-v2:0', body='{""inputText"":""test embedding"",""dimensions"":1024,""normalize"":true}', contentType='application/json', accept='application/json'); print('Bedrock embedding reachable:', r['ResponseMetadata']['HTTPStatusCode'])"
```

You do not need the AWS CLI for this project. `boto3` is included in
`scripts/requirements-ingestion.txt`. Verify the AWS identity directly:

```bash
python - <<'PY'
from dotenv import load_dotenv
import boto3
import os

load_dotenv('.env')
identity = boto3.client('sts', region_name=os.getenv('AWS_REGION', 'us-east-1'))
print(identity.get_caller_identity()['Arn'])
PY
```

Then run the ingestion command:

```powershell
pip install -r scripts/requirements-ingestion.txt
python scripts/load_knowledge_qdrant.py
```

Local vectors are stored in `.qdrant/` and are ignored by Git. This is fine for
a single Codespace during development, but the data does not persist across
Codespace rebuilds and is not shared across backend instances. Use Qdrant
Cloud for anything beyond local testing.

### Qdrant Cloud setup (production)

1. Go to [cloud.qdrant.io](https://cloud.qdrant.io) and create a free account.
2. Create a cluster (the free tier is enough for this corpus size).
3. Open the cluster and copy:
   - **Cluster URL** (looks like `https://xxxxxxxx.us-east4-0.gcp.cloud.qdrant.io:6333`)
   - **API key** (create one under the cluster's API Keys tab)
4. Set these in `.env` (or Codespaces secrets):

```env
QDRANT_URL=https://xxxxxxxx.us-east4-0.gcp.cloud.qdrant.io:6333
QDRANT_API_KEY=your-qdrant-api-key
```

5. Leave `QDRANT_LOCAL_PATH` as-is; it is only used when `QDRANT_URL` is empty.
6. Re-run ingestion so the vectors land in the cloud cluster instead of the
   local `.qdrant/` directory:

```bash
python scripts/load_knowledge_qdrant.py
```

No code changes are needed for this switch — [backend/knowledge_retrieval.py](backend/knowledge_retrieval.py)
already checks `QDRANT_URL`/`QDRANT_API_KEY` first and falls back to local
storage only when they are empty.

### Minimal Codespaces environment

For the local Qdrant path, add these as Codespaces secrets or variables:

```text
AWS_ACCESS_KEY_ID          secret
AWS_SECRET_ACCESS_KEY      secret
AWS_REGION                 us-east-1
BEDROCK_EMBEDDING_MODEL    amazon.titan-embed-text-v2:0
BEDROCK_EMBEDDING_DIMENSIONS  1024
QDRANT_LOCAL_PATH          .qdrant
```

Leave these empty for local Qdrant:

```text
QDRANT_URL
QDRANT_API_KEY
```

The AWS identity needs `bedrock:InvokeModel` for the Titan embedding model.
Restart the Codespace after adding secrets, then verify without printing any
secret values:

```bash
python - <<'PY'
import os
for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION"):
	print(name, bool(os.getenv(name)))
PY
```

## Chat History Persistence

Chat sessions and messages are stored in Snowflake, not in memory or the
browser. This means conversations survive backend restarts and are shared
across any number of backend instance

Run once as `ACCOUNTADMIN`:

```text
scripts/chat_history_setup.sql
```

This creates:

```text
SUPPLY_CHAIN_ONTOLOGY_METADATA.APP.SESSIONS
SUPPLY_CHAIN_ONTOLOGY_METADATA.APP.MESSAGES
```

[backend/chat_store.py](backend/chat_store.py) writes the user question and
the assistant's response (including generated SQL, validation status, cost
estimate, and row count) after every `/api/chat` call. This uses the same
`SNOWFLAKE_USER`/`SNOWFLAKE_PASSWORD` already configured for query execution
— no new credentials are needed.

Endpoints:

```text
GET    /api/sessions/{session_id}/history   rehydrate a conversation
DELETE /api/sessions/{session_id}           clear a conversation
```

The React frontend stores `session_id` in `localStorage`, loads history on
page load, and appends new turns as they happen. Click **New chat** to start
a fresh session.

If `SNOWFLAKE_PASSWORD` is not configured, persistence is silently skipped
(`ChatStoreUnavailable` is caught) so the chat flow keeps working without
history — this matches the same fail-open behavior as query execution.

Install and index the corpus:

```bash
pip install -r scripts/requirements-ingestion.txt
python scripts/load_knowledge_qdrant.py
```

The first run creates `.qdrant/` and stores the 1024-dimensional Bedrock
vectors locally. Do not commit that directory.

## Local Backend Check

From this repository root:

```powershell
python -m pip install python-dotenv
python -m compileall -q backend
```

The Cortex client is in [backend/cortex_analyst.py](backend/cortex_analyst.py). It sends questions to Cortex Analyst, extracts generated SQL, validates it, evaluates query execution cost, and runs approved SQL queries on Snowflake.

## Running the Application

### Prerequisites & Setup

1. Copy `.env.example` to `.env` at the root of the repository and configure your Snowflake, AWS (Bedrock), and Qdrant credentials.
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### 1. Running the Backend Server (FastAPI)

From the repository root (`Supply-Chain-Ontology`):

1. Activate the Python virtual environment:
   ```bash
   source .venv/bin/activate
   ```
   *(Note: if `.venv` does not exist yet, create it with `python3 -m venv .venv` and run `pip install -r requirements.txt`)*

2. Launch the FastAPI dev server with `uvicorn`:
   ```bash
   uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
   ```

- **API Server Address**: `http://127.0.0.1:8000`
- **Health Check**: `http://127.0.0.1:8000/api/health`
- **Interactive API Docs (Swagger UI)**: `http://127.0.0.1:8000/docs`

### 2. Running the Frontend Server (React + Vite)

1. Open a new terminal window, navigate to the `frontend` directory, and install dependencies (if not done already):
   ```bash
   cd frontend
   npm install
   ```

2. Start the Vite development server:
   ```bash
   npm run dev
   ```

- **Application URL**: `http://localhost:5173`
- **Backend API Proxy**: `frontend/vite.config.ts` automatically proxies `/api` requests to `http://127.0.0.1:8000`.

