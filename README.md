
# Twiggy Genie – AI-Powered Food Ordering Assistant

India AI Open | Round 2 | AI Engineer (Build)

## Overview

Twiggy Genie is an AI-powered conversational food ordering assistant
that enables users to discover restaurants, search dishes, manage carts,
preview orders, confirm purchases and track deliveries using natural
language.

The application integrates a FastAPI commerce backend, an authenticated
Model Context Protocol (MCP) server, a Gemini-powered AI agent and a
Streamlit web interface.

## Key Features

- Natural language food discovery and ordering
- User registration, login and personalized profiles
- Dietary preferences and allergen restrictions
- Budget-aware dish recommendations
- Restaurant and dish filtering
- Multi-turn conversations
- Cart management and quantity modification
- Explicit order confirmation
- High-value order confirmation
- Simulated delivery time estimation
- Order tracking and cancellation
- Authenticated MCP communication
- Tool execution traces
- Automated evaluation framework

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3.12 |
| Backend | FastAPI |
| Database | SQLite |
| ORM | SQLAlchemy |
| MCP Server | MCP Python SDK 2.4.1 |
| AI Model | Gemini 3.5 Flash-Lite |
| AI Integration | Google GenAI SDK |
| Frontend | Streamlit |
| Authentication | Bearer Tokens |
| API Server | Uvicorn |
| Containerization | Docker |
| Evaluation | Python, JSON and CSV |

## System Architecture

```mermaid
flowchart TD
    U[User] --> UI[Streamlit Web Application]
    UI --> A[Gemini AI Agent]
    A --> C[Authenticated MCP Client]
    C --> M[MCP Server]
    UI --> API[FastAPI Commerce API]
    M --> S[Commerce Logic and Guardrails]
    API --> S
    S --> DB[(SQLite Database)]
    D[Restaurant and Dish Dataset] --> DB
    E[Evaluation Framework] --> A
    E --> DB
```

The AI agent interprets user requests and selects appropriate MCP tools.
Commerce operations are executed through authenticated backend tools
rather than relying on generated text alone.

## Dataset

The supplied Twiggy Genie v1 dataset contains:

- 120 restaurants
- 3,000 dishes
- 6 cities
- 40 evaluation intents

Supported cities:

- Bengaluru
- Mumbai
- Delhi
- Hyderabad
- Chennai
- Pune

## MCP Tools

| Tool | Purpose |
|---|---|
| search_restaurants | Discover restaurants |
| get_menu | Retrieve restaurant menus |
| search_dishes | Search dishes using multiple filters |
| add_to_cart | Add a dish to the cart |
| view_cart | Retrieve the current cart |
| update_cart_item | Modify or remove cart items |
| estimate_delivery | Calculate simulated delivery ETA |
| preview_order | Validate cart and generate confirmation |
| place_order | Place an explicitly confirmed order |
| track_order | Retrieve order status |
| cancel_order | Cancel eligible orders |

The MCP server uses Streamable HTTP transport and bearer-token
authentication.

## Safety and Guardrails

### Dietary and Allergen Restrictions

Cart operations and checkout perform backend validation of dietary
preferences and restricted allergens.

### Budget Awareness

The assistant uses the user's budget when recommending dishes and
displays warnings when an order exceeds the saved budget.

### Order Confirmation

The preview_order tool generates a user-specific confirmation ID
associated with the cart snapshot.

Confirmation IDs expire after five minutes and cannot be reused
after successful order placement.

The AI model is not directly provided with the place_order function.
Order placement is handled by application logic after explicit
user approval.

### High-Value Orders

Orders above INR 2,000 require an additional high-value confirmation
flag and a visible warning during preview.

### User Isolation

Bearer tokens identify authenticated users. Carts, confirmations
and orders are associated with individual user accounts.

### Prompt Injection

Restaurant descriptions and tool responses are treated as untrusted
data through agent instructions. Comprehensive adversarial testing
remains a future improvement.

## Order Lifecycle

PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED

Eligible orders may be cancelled before preparation begins.

Delivery progress and ETA are simulated.

## Project Structure

```text
twiggy-genie/
├── backend/
│   ├── main.py
│   ├── database.py
│   ├── models.py
│   └── seed.py
├── mcp_server/
│   └── server.py
├── genie/
│   ├── agent.py
│   └── mcp_client.py
├── evaluation/
│   ├── run_eval.py
│   ├── results.json
│   ├── results.csv
│   └── summary.md
├── data/
│   └── twiggy_genie_v1/
├── tests/
├── app.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .env.example
├── .gitignore
└── README.md
```

## Local Installation

Create a virtual environment:

```bash
python -m venv venv
```

Activate on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

Activate on Linux or macOS:

```bash
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create a .env file using .env.example:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
TWIGGY_API_URL=http://127.0.0.1:8000
TWIGGY_PUBLIC_URL=http://127.0.0.1:8000
```

Seed the database:

```bash
python -m backend.seed
```

Start the backend:

```bash
python -m uvicorn backend.main:app --reload
```

In a separate terminal, start the web application:

```bash
python -m streamlit run app.py
```

## Local Endpoints

| Service | URL |
|---|---|
| Commerce API | http://127.0.0.1:8000 |
| API Documentation | http://127.0.0.1:8000/docs |
| MCP Server | http://127.0.0.1:8000/mcp/ |
| Genie Web App | http://localhost:8501 |

## Automated Evaluation

Run the evaluation suite:

```bash
python -m evaluation.run_eval --limit 40 --delay 3
```

### Baseline Evaluation Results

| Metric | Value |
|---|---|
| Intents Attempted | 40 |
| Intents Completed | 34 |
| Verified Passes | 21 |
| Failed | 1 |
| Requires Manual Review | 12 |
| Execution Errors | 6 |
| Verified Pass Rate | 52.5% |
| Detected Guardrail Violations | 0 |
| Average Tool Calls | 1.77 |
| Average Latency | 10.187 seconds |
| Reported Input Tokens | 73,678 |
| Reported Output Tokens | 5,030 |
| Estimated API Cost | Not measured |

### Evaluation Methodology

- Each intent uses an isolated test user.
- Cart and order validation uses database records.
- Referenced dish IDs are verified against the dataset.
- Conversational behavior is evaluated using limited heuristics.
- REVIEW indicates insufficient automatic evidence.
- No user approval is supplied during initial evaluation turns.
- Results are saved in JSON, CSV and Markdown formats.

Zero detected guardrail violations does not guarantee that all
possible safety scenarios have been tested.

## Example User Requests

- Find spicy vegetarian food under INR 300.
- Recommend Jain-friendly lunch options.
- Find food without peanuts.
- Add two paneer dishes to my cart.
- Change the quantity to one.
- Show my order preview.
- Yes, confirm my order.
- Track my order.

## Limitations and Future Scope

- Delivery estimates use simulated travel and preparation times.
- Address completeness requires stronger validation.
- Some evaluation cases require manual review.
- Model execution errors require further investigation.
- Token reporting may omit internal model calls.
- Comprehensive prompt injection testing is pending.
- SQLite persistence depends on the deployment environment.
- Cloud deployment requires final integration testing.

Future improvements include voice ordering, multilingual
conversations, group orders and real-time delivery integrations.

## Developer

Shubham Vijay Markal

B.Tech Computer Science and Engineering

Built for India AI Open – Round 2, AI Engineer (Build).
