<p align="center"><a href="https://daily.leanrobo.com"><img src="docs/images/banner.jpg" alt="RoboDaily — Ten embodied-AI papers a day" width="100%"></a></p>

<p align="center">
  <a href="https://daily.leanrobo.com/?ref=badge"><img src="https://daily.leanrobo.com/badge.svg" alt="Featured in RoboDaily"></a>
  <a href="https://daily.leanrobo.com"><img src="https://img.shields.io/badge/live-daily.leanrobo.com-2f5bd3" alt="Live site"></a>
  <a href="https://github.com/qzhou711/robodaily/stargazers"><img src="https://img.shields.io/github/stars/qzhou711/robodaily?style=flat&logo=github&color=f5c518" alt="GitHub stars"></a>
  <img src="https://img.shields.io/badge/updated-every%20arXiv%20day-e8590c" alt="Updated">
  <img src="https://img.shields.io/badge/LLM-Qwen4--35B--A3B%20(local)-7b3fe4" alt="Local LLM">
  <img src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <a href="https://github.com/qzhou711/robodaily/commits"><img src="https://img.shields.io/github/last-commit/qzhou711/robodaily?color=555" alt="Last commit"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2b9348" alt="MIT"></a>
</p>

# RoboDaily

**Ten embodied-AI papers a day, each with its Figure 1, three sentences and a transparent score.** → https://daily.leanrobo.com

[中文说明](README_zh.md) · Sister project: [RoboFig](https://github.com/qzhou711/robofig), a gallery of robotics "Figure 1"s.

Every morning RoboDaily reads the new arXiv announcement (all of cs.RO, plus cs.CV / cs.LG / cs.AI papers matching embodied keywords) and Hugging Face Daily Papers. A local LLM screens about 170 candidates, reads the first pages of the top 36, and publishes a static page with the 10 best.

- **One issue every arXiv day**: 10 picks plus 10 "also worth a look", each with Figure 1, a one-line takeaway and problem / idea / result in English and Chinese
- **A score you can audit**: every number on the card comes from the table below, nothing hidden
- **Weekly issue** every Saturday, re-ranked head to head
- **Search** the whole archive by title, institution or topic, with "similar papers" from embeddings
- **Static site**: no database or API at request time; the LLM runs on one local GPU

## Screenshots

[![RoboDaily daily issue](docs/images/home.jpg)](https://daily.leanrobo.com)

| Weekly issue | Search with similar papers |
|---|---|
| ![weekly](docs/images/weekly.jpg) | ![search](docs/images/search.jpg) |

**Mobile**: issue, card, search

![mobile](docs/images/mobile.jpg)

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
.venv/bin/python -m robodaily backfill START END                       # past issues from the arXiv API (5 s between requests, backs off on 429)
.venv/bin/python -m robodaily weekly [2026-W50]                        # weekly issue
```

`scripts/daily.sh` is the cron entry (10:00 Beijing time, about an hour after arXiv's 20:00 ET announcement).

## Etiquette and copyright

- arXiv: RSS and PDF requests are spaced 3 s apart; only the ~36 PDFs needed for scoring are downloaded, and they are never redistributed.
- Hugging Face: public `api/daily_papers` endpoint only.
- Figures belong to the papers' authors and are shown for commentary with links to the source. Search engines may index the pages but not the figures (`noimageindex`, image paths disallowed in robots.txt), AI-training crawlers are blocked, and hotlinking is blocked. Authors who want a figure removed can open an issue.
- Scores are an automated reading aid, not a review. Only the top picks are published.

## Badge for authors

**Was your paper picked by RoboDaily?** Add [![Featured in RoboDaily](https://daily.leanrobo.com/badge.svg)](https://daily.leanrobo.com/?ref=badge) to your project page or README:

```markdown
[![Featured in RoboDaily](https://daily.leanrobo.com/badge.svg)](https://daily.leanrobo.com/?ref=badge)
```

## License

Code: MIT. Figures and paper content: their original authors.
