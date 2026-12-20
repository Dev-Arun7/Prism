"""Saving and loading files. To move to a database later, change only this file."""

import json
from dataclasses import asdict

from prism import config
from prism.models import Review


def _path(folder, name):
    directory = config.DATA_DIR / folder
    directory.mkdir(parents=True, exist_ok=True)
    return directory / name


def _load_json(path):
    """Return the saved data, or None if it is missing or damaged."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _save_json(path, data):
    # ensure_ascii=False keeps Hindi text readable in the file
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# Increase this when the shape of the AI result changes, so old results are redone
ANALYSIS_VERSION = 3


def _safe(text):
    """Keep only characters that are safe in a file name."""
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_")


def load_review(review_id):
    data = _load_json(_path("reviews", f"{review_id}.json"))
    return Review(**data) if data else None


def save_review(review):
    _save_json(_path("reviews", f"{review.id}.json"), asdict(review))


def load_analysis(review_id):
    """Return the saved AI result. Old or different-model results are ignored."""
    # Each model has its own file. Files without a model name are older ones
    data = (_load_json(_path("analysis", f"{review_id}_{_safe(config.OLLAMA_MODEL)}.json"))
            or _load_json(_path("analysis", f"{review_id}.json")))
    if (data and data.get("model") == config.OLLAMA_MODEL
            and data.get("version") == ANALYSIS_VERSION):
        return data["result"]
    return None


def save_analysis(review_id, result):
    data = {"model": config.OLLAMA_MODEL, "version": ANALYSIS_VERSION, "result": result}
    _save_json(_path("analysis", f"{review_id}_{_safe(config.OLLAMA_MODEL)}.json"), data)


def load_vectors(review_id):
    return _load_json(_path("vectors", f"{review_id}.json"))


def save_vectors(review_id, data):
    _save_json(_path("vectors", f"{review_id}.json"), data)


def load_category(product):
    return _load_json(_path("categories", f"{_safe(product)}.json"))


def save_category(product, category):
    _save_json(_path("categories", f"{_safe(product)}.json"), category)


def load_search(product):
    """The video links picked for this product last time."""
    return _load_json(_path("searches", f"{_safe(product)}.json")) or []


def save_search(product, links):
    _save_json(_path("searches", f"{_safe(product)}.json"), links)


def save_report(product, text):
    name = f"{_safe(product) or 'report'}_{_safe(config.OLLAMA_MODEL)}"
    path = _path("reports", f"{name}.md")
    path.write_text(text, encoding="utf-8")
    return path
