<p align="center"><a href="https://daily.leanrobo.com"><img src="docs/images/banner.jpg" alt="RoboDaily — Ten embodied-AI papers a day" width="100%"></a></p>

# RoboDaily

**Ten embodied-AI papers a day, each with its Figure 1, three sentences and a transparent score.** → https://daily.leanrobo.com

[中文说明](README_zh.md) · Sister project: [RoboFig](https://github.com/qzhou711/robofig), a gallery of robotics "Figure 1"s.

Every morning RoboDaily reads the new arXiv announcement (all of cs.RO, plus cs.CV / cs.LG / cs.AI papers matching embodied keywords) and Hugging Face Daily Papers. A local LLM screens about 170 candidates, reads the first pages of the top 36, and publishes a static page with the 10 best.

## How a paper is scored (out of 100)

| Part | Points | How |
|---|---|---|
| Research quality | 50 | half from a rubric (LLM reads the first 3 pages: novelty, significance, evidence, each 1–5, 3 = typical), half from head-to-head comparisons within the issue (see below) |
| Real-robot experiments | 5 | reported physical-robot experiments |
| Open | 10 | code / model / data link (10), or release announced (5) |
| Team | ≤10 | institutions and PIs in [`config/labs.yaml`](config/labs.yaml), capped so it never decides alone |
| Community heat | 20 | Hugging Face Daily Papers upvotes (log scale, 64+ = full) |
| Figure | 5 | design quality of Figure 1, rated by a vision model |

Pure generative-model papers (diffusion / flow, no robotics) can take at most 2 of the 10 slots.

**Head-to-head.** Rubric scores from an LLM cluster around 3–4, so they separate papers poorly. Each paper read in depth also meets 12 random opponents from the same issue; the model is asked which of the two is more worth reading, every pair in both orders, and a disagreement counts as a tie (on the first issue 91% of pairs agreed across orders and A won exactly half the time, so position bias cancels). A Bradley–Terry fit turns the votes into a within-issue percentile worth 0–25 points.

**Weekly issue.** Every Saturday the top 10 of each daily issue of the week meet again (14 opponents each) and the same formula picks the ten of the week: `site/weekly/<YYYY-Www>/`.

**Related papers and search.** Titles and abstracts of every paper that made an issue are embedded with `BAAI/bge-small-en-v1.5` (fastembed / ONNX, runs on the server CPU, ~14 ms a paper). Each card lists up to three related papers from past issues, and `search.html` does keyword search over the archive with precomputed "similar papers". Both are static files; nothing runs at request time.

Numbers in the generated sentences are checked against the paper text; a sentence with a number the paper does not contain is rewritten.

## Pipeline

```
fetch    arXiv RSS (new + cross-list) + HF daily papers (last 3 days, for upvotes)
triage   title + abstract → relevance (core / adjacent / diffusion / off), tags, interest 1–10
deep     top 36: download PDF → affiliations, evidence, code, 3 scores, why-read line;
         problem / idea / result in EN + ZH; Figure 1 extraction + figure score
compare  pairwise comparisons (both orders) → Bradley–Terry percentile
rank     total score, top 10 + 10 "also worth a look"
render   site/<date>/index.html, site/index.html = latest, search.json
weekly   on days without a new issue: last week's top 10s, compared again → site/weekly/<week>/
```

Every stage caches to `data/<date>/`, so a run can be interrupted and resumed.

| Module | Role |
|---|---|
| `robodaily/pipeline.py` | fetch, triage, deep read, ranking, rendering |
| `robodaily/rank.py` | pairwise comparisons and Bradley–Terry fit |
| `robodaily/weekly.py` | weekly issue |
| `robodaily/similar.py` | embeddings, related papers, search index |
| `robodaily/tldr.py` | three-sentence summary with the number check |
| `robodaily/figure.py` | Figure 1 extraction from PDF (from RoboFig) |
| `robodaily/figscore.py` | figure design score (from RoboFig) |
| `robodaily/templates/daily.html`, `about.html` | daily page and About page (zh / en toggle) |
| `robodaily/stats.py` | visitor stats: parses the Nginx log hourly into `data/stats.db` and builds the password-protected `/admin/` page (same method as RoboFig) |
| `config/labs.yaml` | team whitelist |
| `config/nginx/robodaily.conf` | static site, rate limits, bot and hotlink blocking |

## Run it

Needs an OpenAI-compatible model server that supports `response_format` JSON schema and image input (we use llama-server with Qwen4-35B-A3B on one RTX 3090).

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
ROBODAILY_LLM=http://127.0.0.1:8080 .venv/bin/python -m robodaily run   # one issue, ~15 min on a 3090
.venv/bin/python -m robodaily render [DATE]                            # re-rank / re-render from cache
.venv/bin/python -m robodaily compare DATE                              # add head-to-head votes to an existing issue
.venv/bin/python -m robodaily backfill START END                       # past issues from the arXiv API (3 s between requests)
.venv/bin/python -m robodaily weekly [2026-W50]                        # weekly issue
```

`scripts/daily.sh` is the cron entry (10:00 Beijing time, about an hour after arXiv's 20:00 ET announcement).

## Etiquette and copyright

- arXiv: RSS and PDF requests are spaced 3 s apart; only the ~36 PDFs needed for scoring are downloaded, and they are never redistributed.
- Hugging Face: public `api/daily_papers` endpoint only.
- Figures belong to the papers' authors and are shown for commentary with links to the source. The site is `noindex` and blocks hotlinking. Authors who want a figure removed can open an issue.
- Scores are an automated reading aid, not a review. Only the top picks are published.

## License

Code: MIT. Figures and paper content: their original authors.
