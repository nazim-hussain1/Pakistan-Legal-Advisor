---
title: Pakistan Legal Advisor
emoji: ⚖️
colorFrom: green
colorTo: green
sdk: docker
pinned: false
---

# ⚖️ Pakistan Legal Advisor

A multilingual (English, Urdu, Roman Urdu) Retrieval-Augmented Generation chatbot that answers questions about Pakistani constitutional law from an indexed legal corpus, built as a BS Artificial Intelligence Final Year Project (QUEST Nawabshah, 2026).

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Hugging%20Face%20Space-2ea44f)](https://huggingface.co/spaces/nazhussain/Pakistan-Legal-Advisor)
[![Evaluation](https://img.shields.io/badge/Evaluation-Results-blue)](#evaluation)

## Disclaimer

This project is for **research and educational purposes only**. It retrieves and explains provisions from an indexed legal text. It is **not legal advice**, does not create a lawyer-client relationship, and may be incomplete, outdated, or wrong. Consult a qualified advocate for any legal matter.

## Why this project

- Pakistani legal texts are published in English, while many citizens ask their questions in Urdu script or Roman Urdu (Urdu typed in Latin letters).
- Roman Urdu is informal and has no fixed spelling, so general-purpose language identifiers and retrievers handle it poorly.
- General-purpose chatbots answer from model memory and do not point to the provision they relied on. In this project's LLM comparison, Gemini referenced Indian constitutional provisions at high frequency for Pakistani-law questions, versus zero for this system and for ChatGPT (thesis Section 4.6).

This system retrieves passages from a fixed corpus first, then asks the LLM to answer only from those passages and to quote the Article or Section number when it is visible in them.

## Key features

| Feature | Implementation |
| --- | --- |
| Hybrid retrieval | FAISS `IndexFlatIP` (exact search, L2-normalised vectors) + BM25Okapi, fused with Reciprocal Rank Fusion (k = 60) |
| Cross-encoder reranking | `cross-encoder/ms-marco-MiniLM-L-6-v2` reranks the top 20 fused candidates to 5. If the model fails to load, the top 5 RRF candidates are used |
| Three input languages | Urdu-script detection by Unicode range, Roman Urdu detection by keyword heuristic, `langdetect` fallback |
| Roman Urdu / Urdu query bridging | Dictionary-based expansion to English legal terms for retrieval, plus a legal-synonym expansion. The answer is generated in the user's language |
| Small-talk fast path | Regex interception of greetings, "who made you", capability questions, thanks and farewells (English, Roman Urdu, Urdu). No retrieval or LLM call |
| Grounded, structured answers | Language-specific prompts restrict the model to the retrieved context and ask for Legal Basis, Applicable Provision, Conclusion |
| Article/Section citations | The prompt asks the model to quote the Article/Section number if visible in the context. Citations are model-generated text, not structured output |
| Refusal when context is insufficient | Prompt-level: the model is told to return a fixed "not in the dataset" message. A canned message is also returned if retrieval yields no candidates. There is no numeric confidence gate after reranking |
| Short-term conversation memory | Last 6 messages (each truncated to 500 characters) stored in the Flask session cookie and passed to the prompt only to resolve follow-ups. Reset by `POST /chat/new` |
| LLM retry and friendly errors | Up to 2 retries with exponential backoff (base 2 s). Rate-limit errors get a specific message in each language |
| Accounts and history (backend) | Register, login, logout, `/auth/me`, chat sessions and messages, per-user settings in SQLite via Flask-SQLAlchemy |
| Web UI | Single-file HTML/CSS/JS frontend with dark/light themes and a mobile drawer sidebar |
| Deployment | Docker image (Python 3.10-slim), port 7860, GitHub Actions workflow that force-pushes `main` to a Hugging Face Space |

## Architecture

```mermaid
flowchart TD
    Q["User query (POST /chat)"] --> LD["detect_language: Urdu script / Roman Urdu / langdetect"]
    LD --> ST{"check_smalltalk match?"}
    ST -- yes --> CR["Canned response, saved to session memory"]
    ST -- no --> TR["Translate: Roman Urdu or Urdu dictionary to English terms"]
    TR --> EX["expand_query: legal synonyms + Article-number hint"]
    EX --> DENSE["Dense: multi-qa-mpnet embedding, FAISS top 40, score >= 0.16"]
    EX --> SPARSE["Sparse: BM25Okapi top 40"]
    DENSE --> RRF["Reciprocal Rank Fusion, k = 60, keep top 20"]
    SPARSE --> RRF
    RRF --> NC{"Any candidates?"}
    NC -- no --> NR["Canned 'no relevant provisions' message"]
    NC -- yes --> RR["Cross-encoder rerank to top 5 (translated query, not synonym-expanded)"]
    RR --> CTX["assemble_context: Provision 1..5"]
    CTX --> PR["build_prompt: language-specific prompt + last 6 messages"]
    HIST["Session memory"] --> PR
    PR --> LLM["Gemini via google-genai, MODEL_NAME, retry with backoff"]
    LLM --> OUT["Answer text: Legal Basis, Applicable Provision, Conclusion"]
    OUT --> SAVE["Push to session memory; persist to SQLite if user logged in and save_history is on"]
```

Notes on the real flow:

- Translation and synonym expansion run inside `hybrid_retrieve`. The reranker receives the translated query for Roman Urdu/Urdu and the raw query for English, not the synonym-expanded string.
- `MIN_SCORE = 0.16` is applied only to FAISS candidates. BM25 candidates are not score-filtered.
- Failed LLM calls return a friendly message and are not written to conversation memory.

## Tech stack

| Component | Choice |
| --- | --- |
| Language / runtime | Python 3.10 (Docker base image `python:3.10-slim`) |
| Web framework | Flask, Flask-SQLAlchemy, SQLite |
| Embedding model | `sentence-transformers/multi-qa-mpnet-base-dot-v1` (768-d). Fallback if it fails to load: `paraphrase-multilingual-MiniLM-L12-v2` |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| Vector search | `faiss-cpu`, `IndexFlatIP` |
| Sparse search | `rank-bm25` (BM25Okapi, lowercase whitespace tokens) |
| Chunking | `langchain-text-splitters` (`RecursiveCharacterTextSplitter`) |
| Language detection | Custom Roman Urdu keyword set + `langdetect` |
| LLM | Google Gemini via `google-genai`. Default `MODEL_NAME=gemini-flash-lite-latest`; `FALLBACK_MODEL_NAME=gemini-2.0-flash` is configured (see Limitations) |
| Data / numerics | pandas, numpy, PyTorch (CPU wheel index) |
| Config | python-dotenv |
| Frontend | Vanilla HTML/CSS/JS, `marked` for Markdown, Geist and Inter fonts, Material Symbols |
| Packaging | Docker, GitHub Actions to Hugging Face Spaces |

Dependency versions are not pinned in `Requirements.txt`; the Docker build installs the latest compatible releases at build time.

## Knowledge base

| Item | Detail |
| --- | --- |
| Primary document | Constitution of the Islamic Republic of Pakistan (2025 edition, including the 27th Amendment) |
| Dataset file | `data/fyp_cleaned_dataset.csv` (Git LFS, about 55 MB, about 566k rows). The Constitution body sits at rows 328,676–334,922 and uses numbered headings such as `10.`, `10A.`, `25A.` |
| Other documents in the CSV | The file also contains other documents (for example the OIC Charter). They are indexed but are outside the evaluated scope, and the evaluation covers the Constitution only |
| Chunks | 47,458 (`GET /health` reports the live count) |
| Embeddings | 768-d, L2-normalised, stored in `data/faiss_index.bin`; chunk texts in `data/chunks.npy` |
| Source and date | The original download source and date for the dataset are not recorded in this repository |

**Chunking strategy** (`core/retrieval.py`):

- Text is cleaned first: `Page N` artifacts removed, runs of 3+ underscores or hyphens replaced by a space, runs of 3+ whitespace characters collapsed to two spaces.
- Numeric statutory headings (regex `\n(\d{1,3}[A-Z]{0,3})\.\s+`) are replaced by a unique marker so the splitter can use them as its first boundary.
- `chunk_size=1400`, `chunk_overlap=300`.
- Separator priority: numeric-heading marker, `\nArticle `, `\nPart `, `\nChapter `, blank line, sub-clause patterns (`\n   (`, `\n  (`, `\n (`), newline, space, character.

The same heading regex is duplicated in `evaluation/verify_gold_test_set.py`. Keep the two in sync.

## Evaluation

### Gold test set

`evaluation/gold_test_set_queries.json`: **30 queries = 10 topics × 3 languages** (10 English, 10 Roman Urdu, 10 Urdu script). Each entry has an expected Article number and fallback keywords.

| Topic | Expected article |
| --- | --- |
| T1 Arrest and detention safeguards | 10 |
| T2 Right to fair trial | 10A |
| T3 Freedom of movement | 15 |
| T4 Freedom of assembly | 16 |
| T5 Freedom of speech | 19 |
| T6 Right to information | 19A |
| T7 Property rights / compulsory acquisition | 24 |
| T8 Equality and non-discrimination | 25 |
| T9 Right to education | 25A |
| T10 Federal Constitutional Court (27th Amendment) | none (keyword-only match) |

`evaluation/gold_test_set.json` holds 296 extracted article entries used as the reference text for the article numbers. It contains no Federal Constitutional Court entry, which is why T10 is scored by keywords only.

### Retrieval results (top-5, 30 queries)

Source: `results/retrieval_eval_summary.json`. There is one relevant provision per query, so Recall@5 equals Hit Rate@5.

**Hit rate / Recall@5**

| Language | FAISS only | BM25 only | Hybrid RRF | Hybrid + Reranker |
| --- | --- | --- | --- | --- |
| English (n=10) | 100% | 90% | 100% | 100% |
| Roman Urdu (n=10) | 90% | 80% | 90% | 80% |
| Urdu script (n=10) | 60% | 60% | 70% | 60% |
| **Overall (n=30)** | **83.3%** | **76.7%** | **86.7%** | **80.0%** |

**Precision@5 / F1@5** (F1 computed per query, then averaged)

| Language | FAISS only | BM25 only | Hybrid RRF | Hybrid + Reranker |
| --- | --- | --- | --- | --- |
| English | 0.54 / 0.65 | 0.60 / 0.69 | 0.64 / 0.73 | 0.76 / 0.83 |
| Roman Urdu | 0.44 / 0.54 | 0.48 / 0.56 | 0.56 / 0.66 | 0.48 / 0.55 |
| Urdu script | 0.28 / 0.37 | 0.38 / 0.43 | 0.38 / 0.45 | 0.38 / 0.44 |
| **Overall** | 0.42 / 0.52 | 0.49 / 0.56 | 0.53 / 0.61 | 0.54 / 0.61 |

Observations from the raw per-query file (`results/retrieval_eval_raw.json`):

- Hybrid RRF has the best overall hit rate. Adding the reranker raises English precision (0.64 to 0.76) but lowers Roman Urdu and Urdu-script hit rate by one query each. The reranker is English-only (MS MARCO), which is a plausible cause but was not isolated experimentally.
- T6 (Right to Information) is missed in Roman Urdu and Urdu script by every method. The translation dictionaries have no entry for `maloomat` / `معلومات` (information).

**How relevance is judged** (`evaluation/evaluate_retrieval.py`): a retrieved chunk counts as relevant if it matches the regex `Article <N>` **or** contains any of the entry's keywords. The Constitution body uses bare numeric headings, so the article regex mostly matches cross-references, and the keyword fallback does much of the work. Treat these figures as lenient, not strict article-level retrieval accuracy. T10 is keyword-only and includes very generic keywords (for example "jurisdiction"), so its hits are weak evidence.

Not measured: MRR, Recall@k for k other than 5, faithfulness, answer relevance, and correct-refusal rate.

### Answer quality (thesis Table 4.2)

The 30 generated answers were scored against the reference article text using a fixed rubric. Per-query scores are reported in the thesis, not in this repository.

| Metric | English | Roman Urdu | Urdu script | Overall |
| --- | --- | --- | --- | --- |
| Factual accuracy (0–5) | 4.2 | 2.6 | 2.4 | 3.07 |
| Article citation accuracy | 78% | 44% | 22% | 48% |
| Language appropriateness (0–5) | 5.0 | 4.8 | 5.0 | 4.93 |
| Completeness (0–5) | 4.5 | 2.6 | 2.4 | 3.17 |

### LLM comparison

A separate comparison (script `evaluate_llm_comparison.py`, reported in thesis Section 4.6) checked how often each system cites provisions from the wrong jurisdiction. Gemini referenced Indian constitutional provisions at high frequency; this system and ChatGPT produced none.

### Reproduce

Run from the repository root (requires the LFS data files and the embedding/reranker models; no Gemini key is needed for retrieval evaluation):

```bash
# 1. Sanity-check gold article numbers against the dataset (fast, no models)
python -m evaluation.verify_gold_test_set \
  --dataset data/fyp_cleaned_dataset.csv \
  --gold evaluation/gold_test_set_queries.json \
  --out evaluation/verification_report.json

# 2. Retrieval evaluation (writes results/retrieval_eval_raw.json, _summary.json, _summary.csv)
python -m evaluation.evaluate_retrieval \
  --gold evaluation/gold_test_set_queries.json --k 5 --candidates 20 --out results
```

If you change chunking, delete `data/faiss_index.bin` and `data/chunks.npy` first so the index is rebuilt.

## Example

Gold-set query T1-EN:

> **Q:** What are my rights if I am arrested by the police in Pakistan?

The reference provision for this query is **Article 10 (Safeguards as to arrest and detention)**: a person who is arrested must be informed of the grounds of arrest, may consult and be defended by a legal practitioner of their choice, and must be produced before a magistrate within twenty-four hours, excluding journey time.

Answers follow this structure: **Legal Basis → Applicable Provision → Conclusion**, with the Article number quoted when it appears in the retrieved context. Try the query on the [live demo](https://huggingface.co/spaces/nazhussain/Pakistan-Legal-Advisor) in English, Roman Urdu (`Agar police mujhe giraftar kare to mere kya huqooq hain?`) or Urdu script.

## Getting started

Prerequisites: Python 3.10, Git with [Git LFS](https://git-lfs.com) (the CSV, FAISS index and chunk file are LFS objects), and a Gemini API key.

### Environment variables

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | Yes | none | The app raises an error at import time if missing |
| `MODEL_NAME` | No | `gemini-flash-lite-latest` | Primary Gemini model |
| `FALLBACK_MODEL_NAME` | No | `gemini-2.0-flash` | Configured but not used by the current request path |
| `APP_SECRET_KEY` (or `FLASK_SECRET_KEY`) | Recommended | random per start | Signs session cookies. If unset, sessions are invalidated on every restart |
| `DATABASE_URL` | No | `sqlite:///data/pla_users.db` | SQLAlchemy database URI |

### Run locally

```bash
git clone https://github.com/nazhussain/pakistan-legal-advisor.git
cd pakistan-legal-advisor
git lfs pull

python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r Requirements.txt

# create a .env file in the repo root
echo "GEMINI_API_KEY=your_key_here" >> .env
echo "APP_SECRET_KEY=change_me"     >> .env

python -m app.Backend
```

Open http://localhost:7860. If `data/faiss_index.bin` and `data/chunks.npy` are missing, the index is built on first start.

### Run with Docker

```bash
docker build -t pakistan-legal-advisor .
docker run -p 7860:7860 \
  -e GEMINI_API_KEY=your_key_here \
  -e APP_SECRET_KEY=change_me \
  pakistan-legal-advisor
```

The SQLite file lives under `data/` inside the container. Mount a volume there if you need accounts and history to survive restarts.

### HTTP endpoints

| Route | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Frontend |
| `/chat` | POST | `{"message": "..."}` returns `{"reply", "language"}` (plus `session_id` when a logged-in user's history is saved) |
| `/chat/new` | POST | Clear conversation memory |
| `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/me` | POST / POST / POST / GET | Accounts and sessions |
| `/history`, `/history/<session_id>`, `/history/clear` | GET / GET, DELETE / DELETE | Saved chat sessions (login required) |
| `/settings`, `/account` | GET, PUT / PUT, DELETE | Per-user settings and profile (login required) |
| `/health` | GET | Chunk count, BM25 and reranker status, index type |
| `/ping` | GET | Liveness check |

## Project structure

```text
.
├── app/
│   ├── Backend.py            # Flask app factory and entry point (python -m app.Backend)
│   ├── config.py             # Paths, retrieval parameters, model names, memory limits
│   ├── auth.py               # Register / login / logout / me, login_required decorator
│   ├── chat_routes.py        # /chat and /chat/new, optional persistence to SQLite
│   ├── user_routes.py        # /history, /settings, /account
│   ├── models.py             # User, ChatSession, ChatMessage, UserSettings
│   └── extensions.py         # SQLAlchemy instance
├── core/
│   ├── rag.py                # End-to-end pipeline orchestration
│   ├── language_detection.py # Urdu script / Roman Urdu / langdetect
│   ├── smalltalk.py          # Greeting, identity, capability, thanks, farewell interception
│   ├── translation.py        # Roman Urdu and Urdu dictionaries, legal synonym expansion
│   ├── retrieval.py          # Chunking, FAISS, BM25, RRF, cross-encoder rerank
│   ├── prompts.py            # Language-specific prompts and history block
│   ├── llm_client.py         # Gemini client with retry (and an unused fallback helper)
│   └── memory.py             # Cookie-based short-term conversation memory
├── data/                     # Git LFS: fyp_cleaned_dataset.csv, faiss_index.bin, chunks.npy
├── evaluation/
│   ├── evaluate_retrieval.py       # 4-method retrieval evaluation
│   ├── verify_gold_test_set.py     # Checks gold article numbers against the dataset
│   ├── gold_test_set_queries.json  # 30-query evaluation set
│   ├── gold_test_set.json          # 296-entry reference article corpus
│   └── EVALUATION_PIPELINE_STEPS.md
├── results/                  # retrieval_eval_raw.json and retrieval_eval_summary.json (canonical); summary CSV
├── templates/Frontend.html   # Single-page UI
├── .github/workflows/sync-to-hub.yml  # Push to main syncs to the Hugging Face Space
├── Dockerfile
├── Requirements.txt
└── README.md
```

## Limitations

- **Corpus coverage.** Evaluation covers the Constitution only. Statutes such as the penal and procedure codes are not part of the evaluated knowledge base. Because the reference article set has no Federal Constitutional Court entry, questions on the 27th Amendment court are only weakly tested.
- **Non-English quality is clearly lower.** Hit rate is 100% (English) versus 90% (Roman Urdu) and 70% (Urdu script) under Hybrid RRF. Scored factual accuracy is 4.2 / 2.6 / 2.4 out of 5.
- **Reranker is English-only and applied to all languages.** In the evaluation it lowers non-English hit rate. Making it language-conditional is untested.
- **The embedding model is English-centric.** Non-English support comes from dictionary translation of query terms, not from a multilingual encoder. Dictionaries use exact substring matching, so inflected or unlisted words (for example, "information") are not expanded.
- **Lenient relevance judgement.** Hit rate counts keyword matches as relevant (see Evaluation), so it overstates strict retrieval accuracy.
- **Language detection false positives.** The Roman Urdu keyword set contains the English word `the`. Short English queries with `the` can be classified as Roman Urdu and answered in Roman Urdu.
- **Small-talk over-matching.** The capability pattern uses an unanchored search for words like `start` and `begin`, so some legal questions containing them can be intercepted with a canned reply.
- **No numeric confidence gate.** Refusal depends on the LLM following the prompt and on the no-candidates path, which BM25 rarely triggers.
- **Citations are not verified.** Article numbers in answers are LLM-written text. Citation accuracy was 48% overall, and one Roman Urdu answer swapped Articles 25 and 25A.
- **LLM behaviour.** Temperature and max tokens are not set in the Gemini call, and the fallback model is not wired into the request path. Mixed Urdu/Latin script has been observed in Roman Urdu output.
- **Source text quality.** The dataset contains PDF-extraction artifacts (broken spacing such as `th e`, mojibake such as `Ã¢ÂÂ`) that affect BM25 tokens and embeddings.
- **Auth and UI.** Passwords use salted SHA-256 rather than a slow KDF such as bcrypt or Argon2. The frontend does not send `session_id`, so each message creates a new saved session, and the History page shows an in-memory list rather than the `/history` API. `/chat` itself does not require login (the UI does).
- **Not legal advice.** See the disclaimer.

## Roadmap

- [ ] Skip the cross-encoder for Roman Urdu and Urdu script queries and re-run the evaluation
- [ ] Wire `call_llm_with_fallback` into `core/rag.py` and set generation parameters explicitly
- [ ] Fix Roman Urdu detection false positives and anchor the capability pattern; add unit tests
- [ ] Extend the translation dictionaries (for example `maloomat`, `ijtima`) and handle inflected forms
- [ ] Compute MRR and Recall@k for several k values; add faithfulness and correct-refusal evaluation
- [ ] Use strict article-level relevance judgement (match numeric headings) and re-report
- [ ] Return structured citations (document, article, clause) instead of relying on model text
- [ ] Try a multilingual embedding model and compare against the current one
- [ ] Migrate to FastAPI and PostgreSQL, add Google OAuth and OpenRouter for multi-LLM support
- [ ] Pin dependency versions and add CI
- [ ] Replace SHA-256 password hashing; send `session_id` from the UI and load `/history` in the History page

## Author

**Nazim Hussain**, AI Engineer (RAG & NLP)
BS Artificial Intelligence, Quaid-e-Awam University of Engineering, Science & Technology (QUEST), Nawabshah. Supervisor: Zeeshan Rasool.

- Portfolio: https://nazimhussainn.netlify.app/
- LinkedIn: https://www.linkedin.com/in/nazim-hussain-508b49212
- GitHub: https://github.com/nazim-hussain1