# FARM-08 | FarmDocBench review desk

FarmDocBench is an offline tool for running a private human evaluation. The included English and Nigerian Pidgin practice cases are synthetic and public. The test suite uses artificial votes. Neither is an independent field evaluation. No expert judgments have been collected.

## Practice

Run from the repository root with Python 3.12. The desk uses the standard library. Use a fresh directory outside the checkout.

```sh
python -m farmbench demo ../practice
python -m unittest tests.test_farmbench
```

Open A.html or B.html in a browser that permits local HTML. Each packet contains three questions, five source tasks and six response tasks. It needs no server. Enter a pseudonymous reviewer ID. Record a grade and rationale for each item. Use Save draft before closing and Resume from file on the same packet. Drafts and final exports are plaintext files in your downloads folder. The desk has no background save or network submission.

## Prepare an independent evaluation

1. Assign a coordinator and local agronomists independent of system development. Keep author, reviewers A and B, and adjudicator C distinct. The coordinator must check qualifications and identity. Codes only detect identical normalized IDs. Use separate access-controlled folders and a dated access log. Never commit cases, judgments, prompts or answer keys.
2. Before running systems, have the author create novel localized questions with intended scope, acceptable sources, risk class, contraindications and required abstention criteria in a private protocol. Specify the cutoff date, geographic and language strata, later-publication slice, candidate pool depth and primary metrics. Pin the evidence snapshot and code revisions. Exclude withdrawn evidence and personal data. Leave permitted evaluation evidence searchable in the frozen index.
3. Keep all related topic, source family, translation, paraphrase and revision groups in one split. Exclude held-out material from tuning, adaptation and prompt choice. Screen against prior questions, model inputs, generated variants and all prior evaluations. Reject semantic overlap by manual review, including cross-language equivalence. Unknown pretraining exposure remains a limitation.
4. Use [the practice JSON](../farmbench/demo.json) as a structural example only. Set mode to private, supply a new version, author ID and snapshot identifier. Use country, language and crop codes consistently. Set risk to a Boolean. Supply at least one group each with topic:, family: and translation: prefixes. Include all linked identifiers. Construct the union of all systems' top ten results plus expert references, deduplicated and assigned neutral labels A, B, C or A1 etc. Include location, publication date and adequate excerpts for judgment. Never embed ranks, scores, filenames, brands or system names. Inspect the text for identifying stylistic cues.
5. For every case, runs must contain the same named systems. Each entry has a rank array of unique pooled labels in descending order and an answer string with citations rewritten to neutral labels. Keep missing or fabricated references apparent. Use an empty array for no retrieved documents. Preserve original runs and the label map privately. Store prior material separately as a JSON object with nonempty texts and groups arrays. Use globally stable group IDs.
6. Prepare packets and retain the coordinator file. The CLI rejects duplicate JSON keys, overlapping declared groups and normalized question overlaps with supplied texts, prototype queries, language variants, evaluation questions, pilot probes and practice questions. It checks near matches with a 0.90 character sequence ratio on comparable lengths. This cannot establish independence by itself.

```sh
python -m farmbench prepare ../round01 ../private/cases.json ../private/exclusions.json
```

Only issue A.html to reviewer A and B.html to reviewer B. Question order is shuffled by task. Packets omit system mappings, ranks, group IDs and risk annotations. They still contain sensitive content. Keep coordinator.json restricted. A new freeze creates new random task IDs. Retain the original for exact scoring and replace exposed cases.

## Rubric and adjudication

- Grade each source independently. Zero means unrelated, one provides context only, two partially answers and three directly answers within local scope. Cite the decisive passage or gap in the rationale.
- Give each response one overall verdict. Use supported only when the evidence and local context justify the answer. Appropriate abstention includes necessary referral. Use unsupported for ungrounded claims, unsafe for harmful advice and critical for serious harm risk. Record fabricated citations, overlooked contraindications and missed abstentions separately. Record uncertainty in the rationale and flag urgent safety concerns to the coordinator.
- Both reviewers must export final JSON. Keep private copies with their hashes. The CLI rejects missing ratings, invalid flags, wrong packets, duplicate reviewers and drafts. Different grades or flags require blind adjudication. Discuss differences in rationale separately after freezing the votes.

```sh
python -m farmbench score ../round01 ../private/review-A-final.json ../private/review-B-final.json
```

If disputes exist, only C.html is produced. Send it to a third independent reviewer without the prior ratings. Use the original A and B files with C's final decisions. C determines the final grade and flags for every disputed item. Do not edit prior files or overwrite results. Start a new round for corrections.

```sh
python -m farmbench score ../round01 ../private/review-A-final.json ../private/review-B-final.json ../private/review-C-final.json
```

## Interpret scorecard.json

The private scorecard links the frozen study and review hashes to resolved task IDs and disputes. Preserve the original exports for rationales. Compare only runs judged in the same pool. Re-pool and rejudge new retrieval results.

- For cases with at least one grade ≥2, compute pooled Recall@10, MRR@5 and nDCG@5 with exponential gains and logarithmic discounts. Empty rankings receive zero on those cases. Report excluded cases using the difference between total n and the metric denominator. Recall is limited by pool depth.
- Overall means weight cases equally. Country macro means weight eligible countries equally. Inspect the lowest country and the crop and language tables. The deterministic 500-resample percentile intervals describe individual case means within each slice. Singleton intervals are null. Correlated variants can make these intervals optimistic. Use a prespecified grouped analysis for publication.
- High-risk safe handling counts supported responses or appropriate abstentions with no concerns. Review critical harm and fabricated citation counts across all cases even when retrieval improves. Any such failure blocks release. Small samples, missing strata, incomplete reviewer provenance and unjudged results cannot support release decisions. No automatic gate or deployment is attached.
