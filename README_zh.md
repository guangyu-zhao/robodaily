<p align="center"><a href="https://daily.leanrobo.com"><img src="docs/images/banner.jpg" alt="RoboDaily — 每天 10 篇具身智能论文" width="100%"></a></p>

<p align="center">
  <a href="https://daily.leanrobo.com/?ref=badge"><img src="https://daily.leanrobo.com/badge.svg" alt="Featured in RoboDaily"></a>
  <a href="https://daily.leanrobo.com"><img src="https://img.shields.io/badge/live-daily.leanrobo.com-2f5bd3" alt="Live site"></a>
  <a href="https://github.com/qzhou711/robodaily/stargazers"><img src="https://img.shields.io/github/stars/qzhou711/robodaily?style=flat&logo=github&color=f5c518" alt="GitHub stars"></a>
  <img src="https://img.shields.io/badge/%E6%9B%B4%E6%96%B0-%E6%AF%8F%E4%B8%AA%E5%85%AC%E5%B8%83%E6%97%A5-e8590c" alt="Updated">
  <img src="https://img.shields.io/badge/LLM-Qwen4--35B--A3B%20(local)-7b3fe4" alt="Local LLM">
  <img src="https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <a href="https://github.com/qzhou711/robodaily/commits"><img src="https://img.shields.io/github/last-commit/qzhou711/robodaily?color=555" alt="Last commit"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2b9348" alt="MIT"></a>
</p>

# RoboDaily

**每天 10 篇具身智能论文：一张主图，三句话，一个透明的分数。** → https://daily.leanrobo.com

[English](README.md) · 姊妹项目：[RoboFig](https://github.com/qzhou711/robofig)（机器人论文 Figure 1 图库）

每天早上，RoboDaily 读取 arXiv 当天公布的论文（cs.RO 全量，加上 cs.CV / cs.LG / cs.AI 里命中具身关键词的）和 Hugging Face Daily Papers。本地大模型先初筛约 170 篇候选，再精读前 36 篇的前几页，最后生成一个静态页面，放出前 10 篇。

- **arXiv 每个公布日一期**：精选 10 篇，另有 10 篇"也值得一看"；每篇有主图、一句话要点，以及中英文的问题 / 方法 / 结果
- **分数可以核对**：卡片上每个分数都来自下面的评分表，没有隐藏项
- **周刊**：每周六把本周各期的前 10 名放在一起两两比较，重新排出 10 篇
- **搜索**：按标题、单位、方向检索所有入选论文，每篇附语义相似的论文
- **纯静态网站**：访问时不查数据库、不调接口；大模型跑在一张本地显卡上

## 截图

[![RoboDaily 每日一期](docs/images/home_zh.jpg)](https://daily.leanrobo.com)

| 周刊 | 搜索与相似论文 |
|---|---|
| ![weekly](docs/images/weekly_zh.jpg) | ![search](docs/images/search_zh.jpg) |

**手机端**：首页、论文卡片、搜索

![mobile](docs/images/mobile_zh.jpg)

## 评分（满分 100）

| 项目 | 分值 | 怎么算 |
|---|---|---|
| 研究质量 | 50 | 模型读论文前 3 页：新意 15 + 重要性 15 + 实验证据 20（各 1–5 分，3 分 = 典型水平） |
| 真机实验 | 5 | 报告了实体机器人实验 |
| 开源 | 10 | 给出代码 / 模型 / 数据链接 10 分，只宣布将开源 5 分 |
| 团队 | ≤10 | 命中 [`config/labs.yaml`](config/labs.yaml) 里的机构或 PI；设上限，不会单独决定排名 |
| 社区热度 | 20 | HF Daily Papers 票数（对数刻度，64 票及以上满分） |
| 主图 | 5 | 视觉模型给 Figure 1 的设计质量打分 |

纯生成模型论文（diffusion / flow，与机器人无关）在前 10 里最多占 2 篇。

三句话和入选理由里的数字都会和原文核对：出现原文没有的数字就重写。

## 流程

```
fetch    arXiv RSS（new + cross-list）+ HF daily papers（近 3 天，取票数）
triage   标题 + 摘要 → 相关性（core / adjacent / diffusion / off）、标签、兴趣分 1–10
deep     前 36 篇：下载 PDF → 作者单位、实验证据、开源情况、三项评分、入选理由；
         中英"问题 / 方法 / 结果"；抽取 Figure 1 并打分
rank     总分排序，前 10 篇 + 10 篇"也值得一看"
render   site/<date>/index.html；site/index.html 是最新一期
```

每一步都缓存到 `data/<date>/`，中断后可以续跑。

| 模块 | 作用 |
|---|---|
| `robodaily/pipeline.py` | 抓取、初筛、精读、排名、生成页面 |
| `robodaily/tldr.py` | 三句话摘要和数字核对 |
| `robodaily/figure.py` | 从 PDF 抽取 Figure 1（来自 RoboFig） |
| `robodaily/figscore.py` | 主图设计打分（来自 RoboFig） |
| `robodaily/templates/daily.html`、`about.html` | 每期页面和"关于"页（中英切换） |
| `robodaily/stats.py` | 访问统计：每小时解析 Nginx 日志写入 `data/stats.db`，生成需要密码的 `/admin/` 后台页（口径与 RoboFig 相同） |
| `config/labs.yaml` | 团队白名单 |
| `config/nginx/robodaily.conf` | 静态站点、限流、拦截爬虫和盗链 |

## 运行

需要一个 OpenAI 兼容的模型服务，支持 `response_format` JSON schema 和图片输入。我们用 llama-server 在一张 RTX 3090 上跑 Qwen4-35B-A3B。

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
ROBODAILY_LLM=http://127.0.0.1:8080 .venv/bin/python -m robodaily run   # 跑一期，3090 上约 15 分钟
.venv/bin/python -m robodaily render [DATE]                            # 只用缓存重新排名、生成页面
```

`scripts/daily.sh` 是定时任务入口（北京时间 10:00，arXiv 美东 20:00 公布约 1 小时后）。

## 访问规范与版权

- arXiv：RSS 和 PDF 请求间隔 3 秒；只下载打分需要的约 36 篇 PDF，不对外分发。
- Hugging Face：只用公开的 `api/daily_papers` 接口。
- 图片版权归论文作者，仅用于介绍和导读，并附原文链接。搜索引擎可以收录网页，但不收录图片（noimageindex，robots.txt 禁止抓取图片目录）；拦截 AI 训练爬虫，禁止盗链。作者如需撤下图片，请提 issue。
- 分数是自动生成的阅读参考，不是审稿意见；只公开入选论文的分数。

## 作者徽章

**你的论文入选过 RoboDaily？** 可以把 [![Featured in RoboDaily](https://daily.leanrobo.com/badge.svg)](https://daily.leanrobo.com/?ref=badge) 放进项目主页或 README：

```markdown
[![Featured in RoboDaily](https://daily.leanrobo.com/badge.svg)](https://daily.leanrobo.com/?ref=badge)
```

## 许可

代码：MIT。图片和论文内容：归原作者所有。
