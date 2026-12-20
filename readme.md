
# Prism – AI-Powered Product Research & Review Analysis

Prism is an AI-powered product research platform designed to help users make informed purchasing decisions by collecting, analysing, and summarising product reviews and discussions from multiple online sources.

Instead of manually going through hundreds of reviews, users can explore consolidated insights about a product, understand its strengths and weaknesses, identify common problems, and discover potential alternatives.

## 🎯 Key Objectives

- **Multi-source Research:** Collect product reviews, discussions, and feedback from different online platforms.
- **Positive & Negative Insights:** Identify what users like and dislike about a product.
- **Common Issues Detection:** Discover recurring complaints and problems reported by multiple users.
- **Review Summarisation:** Convert large volumes of user feedback into concise, meaningful summaries.
- **Alternative Suggestions:** Identify and compare alternative products based on user feedback and relevant features.
- **Evidence-Based Insights:** Provide source references to help users explore the original reviews and discussions.

## 💡 Example Use Case

A user wants to purchase a smartphone and searches for a particular model.

Prism analyses available reviews and discussions to provide:

- Overall user sentiment.
- What users like about the phone.
- Common complaints and drawbacks.
- Frequently reported issues.
- Long-term usage experiences.
- Potential alternatives worth considering.

## 🚀 Vision

The goal is to build a reliable research assistant that transforms scattered online opinions into structured, useful insights, helping users make better-informed purchasing decisions.

## 📌 Project Status

Currently in the planning and initial development stage.

Features, architecture, and supported data sources will evolve as the project develops.

## ▶️ How to run

1. Install: `python -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt`
2. Install [Ollama](https://ollama.com) and download the model: `ollama pull qwen2.5:7b`
3. If Ollama is not on `localhost:11434`, copy `.env.example` to `.env` and edit it
4. In `input.txt`, set the product name and number of videos
5. Run: `.venv/bin/python main.py`

For a web page instead, run `.venv/bin/python web.py` and open http://localhost:8000

The **Ask** page answers questions about a product without making a report. It needs one more model: `ollama pull bge-m3`

You can also give them in the command: `.venv/bin/python main.py "Tata Tiago" --videos 5`

The report is saved in `data/reports/`. Tests: `.venv/bin/python -m unittest discover tests`

| File | What it does |
|---|---|
| `src/prism/main.py` | Runs the steps in order |
| `src/prism/config.py` | Settings |
| `src/prism/models.py` | The common shape of a review |
| `src/prism/sources/websites.py` | Finds and reads articles |
| `src/prism/categories.py` | Picks headings for the kind of product |
| `src/prism/sources/youtube.py` | Gets transcripts |
| `src/prism/sources/youtube_search.py` | Finds review videos |
| `src/prism/sources/youtube_comments.py` | Gets comments |
| `src/prism/ai/summarizer.py` | Talks to Ollama |
| `src/prism/fact_check.py` | Removes made-up numbers and names |
| `src/prism/grouping.py` | Merges repeated points |
| `src/prism/ask.py` | Answers questions |
| `src/prism/web_page.py` | The look of the web page |
| `src/prism/web.py` | The web page |
| `src/prism/report.py` | Builds the report |
| `src/prism/storage.py` | Saves and loads files |
