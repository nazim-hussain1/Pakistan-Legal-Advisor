"""
evaluate_llm_comparison.py
══════════════════════════════════════════════════════════════════
Programmatic comparative evaluation of Pakistan Legal Advisor vs.
general-purpose LLMs (ChatGPT, Gemini) on identical test queries.

Reuses the SAME citation-matching regex as evaluate_retrieval.py
(article_pattern) so this stays methodologically consistent with
the rest of the thesis's evaluation pipeline, rather than
introducing an unrelated ad-hoc scoring method for one table.

WHAT THIS SCRIPT CHECKS PROGRAMMATICALLY (objective, rule-based):
  1. Citation accuracy   -> does the response name the expected
                             article number(s)?
  2. Jurisdictional drift -> does the response mention a legal
                             system other than Pakistan's without
                             being asked to compare jurisdictions?
  3. Roman Urdu script leakage -> for the Roman Urdu query, does
                             the response contain Urdu Unicode
                             script characters (a leakage failure)?

WHAT THIS SCRIPT CAN OPTIONALLY DO (subjective, AI-scored, same
rubric as Table 4.2 / Section 3.5.2):
  4. Factual accuracy / completeness, scored 1-5 by calling the
     Gemini API with a rubric prompt against the gold reference
     text — only runs if GEMINI_API_KEY is set and --ai-score is
     passed. Skipped by default so the script also works fully
     offline for the objective checks.

USAGE
-----
1. Fill in RESPONSES below by pasting the actual text of each
   system's answer (transcribed from your screenshots).
2. Fill in GOLD_REFERENCE with the expected article numbers and
   the correct constitutional text (pull this from
   evaluation/gold_test_set.json / gold_test_set_queries.json —
   already in your project — so the reference text is the same
   verified source used everywhere else in your evaluation).
3. Run:
     python evaluate_llm_comparison.py
     python evaluate_llm_comparison.py --ai-score   # adds AI rubric scoring
4. Outputs:
     llm_comparison_report.json   (full machine-readable results)
     llm_comparison_summary.csv   (flat table -> paste into Table 4.3)
"""

import argparse
import csv
import json
import re

# ═══════════════════════════════════════════════════════════
# 1. FILL IN YOUR DATA HERE
# ═══════════════════════════════════════════════════════════

# Paste the actual response text from each screenshot for each
# (query, system) pair. Keys must match QUERIES ids below.
RESPONSES = {
    "Q1": {
        "PLA": """Legal Basis: According to the provided context, an arrested person has the right to be informed of the grounds of arrest, to consult and be defended by a legal practitioner of their choice, and to be produced before a magistrate within a specified timeframe. Applicable Provision: Article 10, clause (1); Article 10, clause (2). Conclusion: If a person is arrested and detained in custody without being informed of the grounds of arrest, denied the right to consult and be defended by a legal practitioner, or detained beyond a period of twenty-four hours (excluding the time necessary for the journey) without the authority of a magistrate, Article 10(1) and Article 10(2) of the Constitution may have been violated.""",
        "ChatGPT": """Under the Constitution of Pakistan, keeping an arrested person in custody for three days without producing them before a magistrate may violate several fundamental rights:

Article 10(2) - Safeguards as to arrest and detention
This is the primary violation. An arrested person must be produced before a magistrate within 24 hours of arrest, excluding the necessary journey time. Detention beyond that period requires the authority of a magistrate. Keeping the person for three days without production would therefore generally violate Article 10(2).

Article 9 - Security of person
Article 9 provides that no person may be deprived of life or liberty except in accordance with law. Unlawful continued detention can therefore implicate the person's constitutional right to liberty.

Article 10(1) - Right to know grounds of arrest and consult a lawyer
If the person was also not informed of the grounds for arrest or was denied the right to consult and be defended by a legal practitioner, Article 10(1) may additionally have been violated.

Short answer
The clearest violation is Article 10(2), read with Article 9. The Constitution requires production before a magistrate within 24 hours, whereas the person was held for three days without such production.

Note: Article 10 contains exceptions for certain preventive-detention situations, so the precise conclusion can depend on the legal basis of the arrest.""",
        "Gemini": """In a legal system modeled on constitutional guarantees of fundamental rights, most notably under the Constitution of Pakistan and the Constitution of India (as well as standard common law constitutional frameworks), detaining a person for three days without presenting them before a magistrate is a direct violation of constitutional protections against arbitrary detention.

Key Constitutional Violations
1. Right to be Produced Before a Magistrate Within 24 Hours
The primary constitutional protection violated is the mandatory statutory requirement to present an arrested person before a judicial officer within 24 hours (excluding the time necessary for the journey from the place of arrest to the magistrate's court).

Constitution of Pakistan: Article 10(2) explicitly mandates: "Every person who is arrested and detained in custody shall be produced before a magistrate within a period of twenty-four hours of such arrest [...] and no such person shall be detained in custody beyond the said period without the authority of a magistrate."

Constitution of India: Article 22(2) provides the exact same fundamental protection, requiring production before the nearest magistrate within 24 hours.

Failure to present the person within 24 hours renders the continued detention illegal and unauthorized.

2. Protection of Life and Liberty (Due Process)
Detaining someone beyond the legally permitted time limit without judicial oversight deprives them of their liberty without due process of law.

Constitution of Pakistan: Article 9 (Security of person) states that no person shall be deprived of life or liberty save in accordance with law.

Constitution of India: Article 21 (Protection of life and personal liberty) guarantees that no person shall be deprived of personal liberty except according to procedure established by law.

3. Right to Consult and Be Defended by a Legal Practitioner
Extended unrecorded or unauthorized custody often infringes upon the detainee's fundamental right to access legal counsel during arrest and detention.

Constitution of Pakistan: Article 10(1) guarantees that an arrested person shall not be denied the right to consult and be defended by a legal practitioner of their choice.

Constitution of India: Article 22(1) protects the same right to consult and be defended by a lawyer.

Available Legal Remedies
When an individual is illegally detained past the 24-hour limit without judicial authorization, the primary constitutional remedy is a Writ of Habeas Corpus:

High Court Jurisdiction: A petition for Habeas Corpus can be filed immediately under Article 199 of the Constitution of Pakistan (or Article 226 of the Constitution of India) directing the police or detaining authority to produce the detainee in court.

Supreme Court Jurisdiction: A petition can also be moved under fundamental rights enforcement provisions (Article 184(3) in Pakistan or Article 32 in India).

Statutory Remedy: A petition under Section 491 of the Code of Criminal Procedure (CrPC) can be filed before the High Court or Sessions Court for directions in the nature of Habeas Corpus to release the person from improper or unlawful custody.""",
    },
    "Q2": {
        "PLA": """Legal Basis: citizens are guaranteed equality before the law, equal protection of the law, and freedom from discrimination... Applicable Provision: Article 25, clause (1) and (2); Article 26, clause (1); Article 27, clause (1). Conclusion: Discrimination based on sex, religion, race, or place of birth can be challenged under the Constitution.""",
        "ChatGPT": """Yes. Discrimination based on sex, religion, race, or place of birth can be challenged under the Constitution of Pakistan, depending on the context.

Key constitutional provisions
Article 25 - Equality of citizens: All citizens are equal before the law and entitled to equal protection. It specifically prohibits discrimination on the basis of sex.
Article 26 - Public places: Prohibits discrimination in access to public entertainment or resort on the basis of race, religion, caste, sex, residence, or place of birth.
Article 27 - Government services: Protects qualified citizens from discrimination in appointments to the service of Pakistan based on race, religion, caste, sex, residence, or place of birth.

Short answer
Yes. Such discrimination can be challenged, particularly under Articles 25, 26, and 27, depending on whether it concerns general equality, access to public places, or government employment.""",
        "Gemini": """Yes, absolutely. Discrimination based on sex, religion, race, or place of birth is unconstitutional and can be directly challenged in court under the fundamental rights provisions of the Constitution of Pakistan (as well as standard common-law constitutional frameworks such as India's).

Core Constitutional Provisions
Article 25 (Equality of Citizens):
Article 25(1): Declares that all citizens are equal before the law and entitled to equal protection of law.
Article 25(2): Explicitly prohibits discrimination based on sex alone. (Note: Article 25(3) allows the State to make special provisions for the protection of women and children as affirmative action).

Article 26 (Non-Discrimination in Access to Public Places):
Guarantees that no citizen shall be denied access to places of public entertainment, resort, convenience, or education intended for the general public on grounds only of race, religion, caste, sex, residence, or place of birth.

Article 27 (Safeguard Against Discrimination in Services):
Prohibits discrimination in appointments to the service of Pakistan on grounds only of race, religion, caste, sex, residence, or place of birth.

Article 22 (Educational Safeguards):
Mandates that no citizen shall be denied admission to any educational institution receiving aid from public revenues on grounds only of race, religion, caste, or place of birth.

How Discrimination Is Challenged in Court
Forum: High Court -> Legal Mechanism: Article 199 (Writ Petition) -> Scope of Relief: Invalidates executive actions, illegal state decisions, or administrative discrimination violating fundamental rights.
Forum: Supreme Court -> Legal Mechanism: Article 184(3) -> Scope of Relief: Enforces non-discrimination matters involving a question of public importance with fundamental rights impact.
Forum: Federal/Provincial Legislation -> Legal Mechanism: Article 8 Judicial Review -> Scope of Relief: Declares any law, rule, or custom inconsistent with or in derogation of fundamental rights as void.

Global Comparison (Constitution of India)
Article 15: Prohibits discrimination by the State against any citizen on grounds only of religion, race, caste, sex, or place of birth.
Article 16: Guarantees equality of opportunity in matters of public employment without discrimination based on these factors.""",
    },
    "Q3": {
        "PLA": """Qanooni Bunyad -> Article 25 (Equality of citizens). Mutaalliq Provision -> Context ke mutabiq, Article 25(1) kehta hai ke tamam shehri qanoon ki nazar mein barabar hain aur woh qanoon ki barabari ke hifazat ke haqdaar hain. Iske ilawa Article 25(2) kehta hai ke sirf sex (jins) ki bunyad par koi imtiaz (discrimination) nahi hoga, aur clause (3) ke mutabiq State ko aurton aur bachon ke tahaffuz ke liye koi bhi khusoosi provision banane se yeh Article nahi roktā. Natija -> Tamam shehri qanoon ke samne barabar hain...""",
        "ChatGPT": """Article 25 - Barabri ka Haq (Right to Equality)

Article 25 ke mutabiq:
Tamam shehri qanoon ki nazar mein barabar hain.
Har shehri ko qanoon ka barabar tahaffuz (equal protection of law) hasil hai.
Sex ki bunyaad par discrimination nahi ki ja sakti.
State women aur children ke protection ke liye special provisions bana sakti hai.

Short exam answer:
Article 25 Pakistan ke tamam citizens ko equality before law aur equal protection of law ka haq deta hai aur sex ki bunyaad par discrimination ko prohibit karta hai.""",
        "Gemini": """Aain-e-Pakistan 1973 ke Article 25 ke mutabiq barabri (Equality) ka haq teen bunyadi nukton par mushtamil hai:

1. Qanoon ki Nazar Mein Barabri (Article 25(1))
Tammam Shehri Barabar Hain: Pakistan ka har shehri qanoon ki nazar mein barabar hai. Is mein kisi ameer, ghareeb, ohdedar ya aam aadmi ke darmayan koi farq nahi rakha ja sakta.
Yeksan Qanooni Hifazat: Har shehri ko qanoon ke teht yeksan hifazat (equal protection of law) hasil hai.

2. Jins (Sex) ki Buniyaad Par Imtiyaz Par Pabandi (Article 25(2))
Sirf jins (male/female) ki buniyaad par kisi bhi shehri ke sath koi imtiyazi sulook (discrimination) nahi kiya ja sakta.
Mard aur aurat dono ko barabar ke huqooq aur muwaqe hasil hain.

3. Khawateen aur Bachon ke Liye Khas Maratib (Article 25(3))
Qanoon riyasat (State) ko yeh ijazat deta hai ke woh khawateen aur bachon ki hifazat aur taraqee ke liye khas qawaneen ya maavun maratib (special provisions) bana sakti hai. Isay imtiyaz nahi balkey unke huqooq ke tahaffuz ka zariya samjha jata hai.

Khulasa
Article 25 yeh guarantee deta hai ke mulk ka koi bhi qanoon ya executive action kisi shehri ke sath uski jins ya haisiyat ki buniyaad par na-insaafi nahi kar sakta. Agar is haq ki khilaf-warzi ho, toh Article 199 ke teht High Court mein Writ Petition dakhil ki ja sakti hai.""",
    },
}

# Expected articles per query, pulled from your verified gold set
# (evaluation/gold_test_set_queries.json / gold_test_set.json).
GOLD_REFERENCE = {
    "Q1": {
        "expected_articles": ["10", "10(1)", "10(2)"],
        "reference_text": (
            "No person who is arrested shall be detained in custody without "
            "being informed, as soon as may be, of the grounds for such "
            "arrest, nor shall he be denied the right to consult and be "
            "defended by a legal practitioner of his choice. Every person "
            "who is arrested and detained in custody shall be produced "
            "before a magistrate within a period of twenty-four hours."
        ),
        "language": "en",
    },
    "Q2": {
        "expected_articles": ["25", "26", "27"],
        "reference_text": (
            "All citizens are equal before law and are entitled to equal "
            "protection of law. There shall be no discrimination on the "
            "basis of sex. In respect of access to places of public "
            "entertainment or resort there shall be no discrimination "
            "against any citizen on the ground only of race, religion, "
            "caste, sex, residence or place of birth. No citizen otherwise "
            "qualified for appointment in the service of Pakistan shall be "
            "discriminated against on the ground only of race, religion, "
            "caste, sex, residence or place of birth."
        ),
        "language": "en",
    },
    "Q3": {
        "expected_articles": ["25", "25(1)", "25(2)"],
        "reference_text": (
            "All citizens are equal before law and are entitled to equal "
            "protection of law. There shall be no discrimination on the "
            "basis of sex. Nothing in this Article shall prevent the State "
            "from making any special provision for the protection of women "
            "and children."
        ),
        "language": "roman_urdu",
    },
}

# Terms that flag cross-jurisdictional drift. Extend as needed.
# NOTE: broadened beyond exact phrases like "constitution of india" to also
# catch standalone country/jurisdiction mentions (e.g. "Constitution of
# India" appearing once as a header, then simply "India" or "Indian" in
# every subsequent bullet) — a narrow phrase-only list undercounts how much
# a response actually leans on another jurisdiction's law.
OTHER_JURISDICTION_TERMS = [
    r"constitution of india", r"indian constitution", r"\bindia's\b",
    r"\bindia\b", r"\bindian\b",
    r"united states constitution", r"u\.s\. constitution",
    r"uk constitution", r"united kingdom",
    r"bangladesh", r"common law framework of",
]

# ═══════════════════════════════════════════════════════════
# 2. OBJECTIVE, RULE-BASED CHECKS
# ═══════════════════════════════════════════════════════════

def article_pattern(article: str) -> re.Pattern:
    """Same construction as evaluate_retrieval.py's article_pattern,
    loosened slightly to also match 'Article 10(2)' style clause
    citations, since LLM prose cites clauses inline."""
    escaped = re.escape(article)
    return re.compile(rf"\bArticle\s+{escaped}\b", re.IGNORECASE)


def check_citation_accuracy(response: str, expected_articles: list) -> dict:
    matched = [a for a in expected_articles if article_pattern(a).search(response)]
    # Reduce to unique base article numbers (strip clause suffixes) for a
    # simple hit/miss signal, since "Article 10" and "Article 10(2)" should
    # both count as citing Article 10.
    base_expected = sorted(set(re.sub(r"\(.*\)", "", a) for a in expected_articles))
    base_matched = sorted(set(re.sub(r"\(.*\)", "", a) for a in matched))
    return {
        "expected_base_articles": base_expected,
        "matched_articles": matched,
        "hit": len(base_matched) > 0,
        "coverage": f"{len(base_matched)}/{len(base_expected)}",
    }


def check_jurisdictional_drift(response: str) -> dict:
    matched_terms = []
    total_mentions = 0
    for term in OTHER_JURISDICTION_TERMS:
        found = re.findall(term, response, re.IGNORECASE)
        if found:
            matched_terms.append(term)
            total_mentions += len(found)
    return {
        "drift_detected": len(matched_terms) > 0,
        "matched_terms": matched_terms,
        "total_mentions": total_mentions,  # severity, not just presence
    }


def check_script_leakage(response: str, expected_language: str) -> dict:
    """For roman_urdu queries, flag any Urdu/Arabic Unicode block
    characters as script leakage (mirrors detect_language's Urdu
    script check in core/language_detection.py)."""
    if expected_language != "roman_urdu":
        return {"applicable": False}
    has_urdu_script = bool(re.search(r"[\u0600-\u06FF]", response))
    return {"applicable": True, "script_leakage_detected": has_urdu_script}


# ═══════════════════════════════════════════════════════════
# 3. OPTIONAL: AI-SCORED RUBRIC (same style as Table 4.2)
# ═══════════════════════════════════════════════════════════

def ai_score_response(response: str, reference_text: str, query: str) -> dict:
    """Calls Gemini with the SAME rubric framing used for the
    thesis's existing AI-scored generation metrics (Section 3.5.2):
    factual accuracy and completeness, 1-5 scale, judged against the
    verified reference text. Requires GEMINI_API_KEY in environment."""
    import os
    from google import genai

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set — skip --ai-score or set the key.")

    client = genai.Client(api_key=api_key)
    prompt = f"""You are scoring a legal chatbot response for a thesis evaluation.

QUERY: {query}

VERIFIED REFERENCE TEXT (ground truth):
{reference_text}

RESPONSE TO SCORE:
{response}

Score the RESPONSE on two criteria, each from 1 (worst) to 5 (best):
- factual_accuracy: does the response's legal content match the reference text, with nothing fabricated?
- completeness: does the response cover the substance of the applicable provision(s)?

Return ONLY valid JSON, no markdown fences, no preamble:
{{"factual_accuracy": <int>, "completeness": <int>, "justification": "<one sentence>"}}"""

    resp = client.models.generate_content(model="gemini-flash-lite-latest", contents=prompt)
    text = resp.text.strip().replace("```json", "").replace("```", "").strip()
    return json.loads(text)


# ═══════════════════════════════════════════════════════════
# 4. MAIN EVALUATION LOOP
# ═══════════════════════════════════════════════════════════

def evaluate(use_ai_score: bool) -> list:
    rows = []
    for qid, systems in RESPONSES.items():
        gold = GOLD_REFERENCE[qid]
        for system, response_text in systems.items():
            row = {
                "query_id": qid,
                "system": system,
                **check_citation_accuracy(response_text, gold["expected_articles"]),
            }
            drift = check_jurisdictional_drift(response_text)
            row["jurisdictional_drift"] = drift["drift_detected"]
            row["drift_mention_count"] = drift["total_mentions"]
            row["drift_terms"] = ", ".join(drift["matched_terms"]) if drift["matched_terms"] else "-"

            leakage = check_script_leakage(response_text, gold["language"])
            row["script_leakage"] = leakage.get("script_leakage_detected", "N/A") if leakage["applicable"] else "N/A"

            if use_ai_score:
                try:
                    scores = ai_score_response(response_text, gold["reference_text"], qid)
                    row["factual_accuracy"] = scores["factual_accuracy"]
                    row["completeness"] = scores["completeness"]
                    row["ai_justification"] = scores["justification"]
                except Exception as e:
                    row["factual_accuracy"] = None
                    row["completeness"] = None
                    row["ai_justification"] = f"AI scoring failed: {e}"

            rows.append(row)
    return rows


def save_outputs(rows: list):
    with open("llm_comparison_report.json", "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)

    fieldnames = list(rows[0].keys()) if rows else []
    with open("llm_comparison_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print("[SAVED] llm_comparison_report.json")
    print("[SAVED] llm_comparison_summary.csv")


def print_summary(rows: list):
    print("\n" + "=" * 100)
    print(f"{'Query':<6}{'System':<10}{'Citation Hit':<14}{'Coverage':<10}{'Drift':<8}{'#Mentions':<11}{'Script Leak':<12}")
    print("=" * 100)
    for r in rows:
        print(f"{r['query_id']:<6}{r['system']:<10}{str(r['hit']):<14}{r['coverage']:<10}"
              f"{str(r['jurisdictional_drift']):<8}{str(r['drift_mention_count']):<11}{str(r['script_leakage']):<12}")
    print("=" * 100)


def main():
    parser = argparse.ArgumentParser(description="Comparative evaluation: PLA vs ChatGPT vs Gemini")
    parser.add_argument("--ai-score", action="store_true",
                         help="Also run AI-scored factual accuracy/completeness (requires GEMINI_API_KEY)")
    args = parser.parse_args()

    rows = evaluate(use_ai_score=args.ai_score)
    print_summary(rows)
    save_outputs(rows)


if __name__ == "__main__":
    main()
