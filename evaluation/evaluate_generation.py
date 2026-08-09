"""
evaluate_generation.py
══════════════════════════════════════════════════════════════════
Produces real data for Thesis Table 4.2 (Response Quality Evaluation
Results) — the counterpart to evaluate_retrieval.py's Table 4.1.

Right now Table 4.2 has numbers (4.3, 91%, 4.8, 4.1 ...) that don't
come from any script in the project — same situation Table 4.1 was
in before retrieval.py's chunking bug was fixed. This script closes
that gap for generation, but honestly:

  - Article/Section CITATION ACCURACY is computed automatically.
    It's just a regex check: does the generated answer actually
    name the gold expected_article anywhere in its text? That's
    objective, so there's no reason to hand-score it.
  - FACTUAL ACCURACY, RESPONSE COMPLETENESS, and LANGUAGE
    APPROPRIATENESS are judgement calls. This script does NOT
    invent numbers for them or silently call an LLM to guess —
    it runs the real RAG pipeline to generate real answers, then
    writes them into a CSV next to three blank columns for YOU
    to fill in by hand (1-5 scale) using gold_test_set.json as
    the reference "ground truth" text for each article.

USAGE
─────
Step 1 — generate real answers from the live RAG pipeline and
build the scoring sheet (this makes ~30 real Gemini API calls,
so it needs GEMINI_API_KEY set, same as running Backend.py):

    python evaluate_generation.py generate \
        --gold gold_test_set_queries.json \
        --out results/generation_eval.csv

Step 2 — open results/generation_eval.csv in Excel/Sheets/LibreOffice.
For each row, read the generated_response next to the query, cross-
check it against the matching entry in gold_test_set.json (the
verified article text), and fill in:

    factual_accuracy           1-5  Does the answer state what the
                                     article actually says, with no
                                     invented/incorrect legal content?
    completeness                1-5  Does it cover the substance of
                                     what the article says, or does it
                                     miss/truncate key parts?
    language_appropriateness    1-5  Is the response actually in the
                                     requested language (Roman Urdu
                                     query -> Roman Urdu answer, no
                                     Urdu-script leakage, etc.)?

Leave a row's score columns blank if you want to exclude it from
that particular average (e.g. a generation call that errored out).

Step 3 — aggregate your filled-in scores into the Table 4.2 shape:

    python evaluate_generation.py aggregate \
        --scored results/generation_eval.csv \
        --out results

This prints the table and writes results/generation_eval_summary.json
and results/generation_eval_summary.csv, mirroring how
evaluate_retrieval.py saves Table 4.1's outputs.
"""

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from statistics import mean

# Same import as evaluate_retrieval.py — triggers the real pipeline
# startup (dataset, embedder, reranker, FAISS/BM25), reusing
# persisted index files if present, so this is the ACTUAL production
# retrieval path, not a re-implementation of it.
import core.retrieval as retrieval
from core.translation import translate_roman_urdu_query, translate_urdu_script_query
from core.prompts import build_prompt
from core.llm_client import call_llm_with_retry
from app.config import Config

LANG_LABELS = {"en": "English", "roman_urdu": "Roman Urdu", "ur": "Urdu Script"}
SCORE_FIELDS = ["factual_accuracy", "completeness", "language_appropriateness"]

CSV_FIELDS = [
    "id", "topic", "language", "query", "expected_article", "keywords",
    "generated_response", "citation_match",
    "factual_accuracy", "completeness", "language_appropriateness",
    "notes",
]


# ═══════════════════════════════════════════════════════════
# Real generation for one gold query. Mirrors core/rag.py's
# rag_query() exactly, minus the smalltalk fast-path (gold
# queries are always legal questions, never greetings) and
# minus Flask session memory (no request context here, and a
# fixed one-shot gold set has no multi-turn history anyway).
# ═══════════════════════════════════════════════════════════

def generate_answer(query: str, lang: str) -> str:
    candidates = retrieval.hybrid_retrieve(query, lang=lang, k=Config.TOP_K)
    if not candidates:
        return "[NO CANDIDATES RETRIEVED]"

    if lang == "roman_urdu":
        rerank_query = translate_roman_urdu_query(query)
    elif lang == "ur":
        rerank_query = translate_urdu_script_query(query)
    else:
        rerank_query = query

    top_chunks = retrieval.rerank(rerank_query, candidates, top_n=Config.RERANK_TOP)
    context = retrieval.assemble_context(top_chunks)
    system_msg, user_prompt = build_prompt(query, context, lang, history=[])
    return call_llm_with_retry(system_msg, user_prompt, max_retries=2, base_delay=2.0)


# ═══════════════════════════════════════════════════════════
# Citation accuracy — the one Table 4.2 metric that's actually
# objective, so it's computed automatically rather than hand-scored.
# ═══════════════════════════════════════════════════════════

def citation_match(answer: str, entry: dict) -> str:
    article = entry.get("expected_article")
    if entry.get("match_mode") != "article" or not article:
        return "n/a"
    pat = re.compile(rf"\b{re.escape(article)}\b", re.IGNORECASE)
    return "yes" if pat.search(answer) else "no"


# ═══════════════════════════════════════════════════════════
# Step 1: generate
# ═══════════════════════════════════════════════════════════

def cmd_generate(args):
    if not os.path.exists(args.gold):
        print(f"[FATAL] Gold query file not found: {args.gold}")
        sys.exit(1)
    with open(args.gold, "r", encoding="utf-8") as f:
        gold_data = json.load(f)
    gold_queries = gold_data["queries"]
    print(f"[OK] Loaded {len(gold_queries)} gold queries from {args.gold}")
    print(f"[OK] Pipeline ready via core.retrieval: {len(retrieval.chunks)} chunks | "
          f"BM25={retrieval.USE_BM25} | Reranker={retrieval.USE_RERANKER}\n")

    rows = []
    for i, entry in enumerate(gold_queries, 1):
        print(f"[{i}/{len(gold_queries)}] {entry['id']} ({entry['language']}) — generating...")
        try:
            answer = generate_answer(entry["query"], entry["language"])
        except Exception as e:
            print(f"  [ERROR] generation failed: {e}")
            answer = f"[GENERATION FAILED: {e}]"

        match = citation_match(answer, entry)
        rows.append({
            "id": entry["id"],
            "topic": entry["topic"],
            "language": entry["language"],
            "query": entry["query"],
            "expected_article": entry.get("expected_article") or "",
            "keywords": "; ".join(entry.get("keywords", [])),
            "generated_response": answer,
            "citation_match": match,
            "factual_accuracy": "",
            "completeness": "",
            "language_appropriateness": "",
            "notes": "",
        })

    out_dir = os.path.dirname(args.out)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    raw_json = os.path.splitext(args.out)[0] + "_raw.json"
    with open(raw_json, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)

    n_article = sum(1 for r in rows if r["citation_match"] in ("yes", "no"))
    n_hit = sum(1 for r in rows if r["citation_match"] == "yes")
    print(f"\n[SAVED] {args.out}")
    print(f"        -> open this, cross-check each generated_response against")
    print(f"           gold_test_set.json, and fill in the 3 blank score columns.")
    print(f"[SAVED] {raw_json}  (raw backup of generated text, in case the CSV gets mangled)")
    if n_article:
        print(f"\n[AUTO] Citation accuracy: {n_hit}/{n_article} = {n_hit/n_article*100:.0f}% "
              f"(article-mode queries only; T10 keyword-mode queries marked n/a)")


# ═══════════════════════════════════════════════════════════
# Step 2: aggregate the hand-scored CSV into Table 4.2's shape
# ═══════════════════════════════════════════════════════════

def cmd_aggregate(args):
    if not os.path.exists(args.scored):
        print(f"[FATAL] Scored CSV not found: {args.scored}")
        sys.exit(1)
    with open(args.scored, "r", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        print("[FATAL] No rows found in scored CSV.")
        sys.exit(1)

    still_blank = [r["id"] for r in rows
                   if not all(str(r.get(fld, "")).strip() for fld in SCORE_FIELDS)]
    if still_blank:
        print(f"[WARN] {len(still_blank)} row(s) still have blank score column(s) — "
              f"those rows are excluded from the relevant averages: {', '.join(still_blank)}")

    by_lang = defaultdict(lambda: {f: [] for f in SCORE_FIELDS})
    citation_by_lang = defaultdict(lambda: [0, 0])  # [hits, total]

    for r in rows:
        lang = r.get("language", "")
        for fld in SCORE_FIELDS:
            val = str(r.get(fld, "")).strip()
            if val:
                try:
                    by_lang[lang][fld].append(float(val))
                except ValueError:
                    print(f"[WARN] {r.get('id')}: non-numeric value {val!r} in {fld}, skipping")
        cm = r.get("citation_match", "")
        if cm in ("yes", "no"):
            citation_by_lang[lang][1] += 1
            if cm == "yes":
                citation_by_lang[lang][0] += 1

    def lang_summary(lang):
        hits, total = citation_by_lang[lang]
        return {
            "factual_accuracy": round(mean(by_lang[lang]["factual_accuracy"]), 2) if by_lang[lang]["factual_accuracy"] else None,
            "citation_accuracy_pct": round(hits / total * 100) if total else None,
            "language_appropriateness": round(mean(by_lang[lang]["language_appropriateness"]), 2) if by_lang[lang]["language_appropriateness"] else None,
            "response_completeness": round(mean(by_lang[lang]["completeness"]), 2) if by_lang[lang]["completeness"] else None,
            "n_scored": len(by_lang[lang]["factual_accuracy"]),
        }

    summary = {lang: lang_summary(lang) for lang in LANG_LABELS}

    all_fact = [v for lang in LANG_LABELS for v in by_lang[lang]["factual_accuracy"]]
    all_comp = [v for lang in LANG_LABELS for v in by_lang[lang]["completeness"]]
    all_lang = [v for lang in LANG_LABELS for v in by_lang[lang]["language_appropriateness"]]
    all_hits = sum(citation_by_lang[l][0] for l in LANG_LABELS)
    all_total = sum(citation_by_lang[l][1] for l in LANG_LABELS)
    summary["overall"] = {
        "factual_accuracy": round(mean(all_fact), 2) if all_fact else None,
        "citation_accuracy_pct": round(all_hits / all_total * 100) if all_total else None,
        "language_appropriateness": round(mean(all_lang), 2) if all_lang else None,
        "response_completeness": round(mean(all_comp), 2) if all_comp else None,
        "n_scored": len(all_fact),
    }

    print("\nTable 4.2 — Response Quality Evaluation Results")
    header = f"{'Metric':<28}" + "".join(f"{LANG_LABELS[l]:>14}" for l in LANG_LABELS) + f"{'Overall':>14}"
    print(header)
    print("-" * len(header))

    def print_row(label, key, suffix=""):
        line = f"{label:<28}"
        for l in list(LANG_LABELS.keys()) + ["overall"]:
            v = summary[l][key]
            line += f"{(f'{v}{suffix}' if v is not None else '—'):>14}"
        print(line)

    print_row("Factual accuracy (/5)", "factual_accuracy")
    print_row("Article citation accuracy", "citation_accuracy_pct", "%")
    print_row("Language appropriateness (/5)", "language_appropriateness")
    print_row("Response completeness (/5)", "response_completeness")

    os.makedirs(args.out, exist_ok=True)
    json_path = os.path.join(args.out, "generation_eval_summary.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    csv_path = os.path.join(args.out, "generation_eval_summary.csv")
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("language,factual_accuracy,citation_accuracy_pct,language_appropriateness,response_completeness,n_scored\n")
        for l in list(LANG_LABELS.keys()) + ["overall"]:
            s = summary[l]
            f.write(f"{l},{s['factual_accuracy']},{s['citation_accuracy_pct']},"
                    f"{s['language_appropriateness']},{s['response_completeness']},{s['n_scored']}\n")

    print(f"\n[SAVED] {json_path}")
    print(f"[SAVED] {csv_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Evaluate Pakistan Legal Advisor generation quality (Thesis Table 4.2)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate", help="Run the real RAG pipeline on the gold set and build a scoring CSV.")
    p_gen.add_argument("--gold", default="gold_test_set_queries.json")
    p_gen.add_argument("--out", default="results/generation_eval.csv")
    p_gen.set_defaults(func=cmd_generate)

    p_agg = sub.add_parser("aggregate", help="Aggregate a hand-scored CSV into Table 4.2 numbers.")
    p_agg.add_argument("--scored", default="results/generation_eval.csv")
    p_agg.add_argument("--out", default="results")
    p_agg.set_defaults(func=cmd_aggregate)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()