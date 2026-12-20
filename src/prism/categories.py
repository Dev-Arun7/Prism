"""Decide what kind of product this is, so the report has suitable headings."""

from prism import config, storage
from prism.ai import summarizer


def find_category(product):
    """Return one of the names in config.CATEGORY_TOPICS (saved per product)."""
    saved = storage.load_category(product)
    if saved in config.CATEGORY_TOPICS:
        return saved

    names = list(config.CATEGORY_TOPICS)
    schema = {
        "type": "object",
        "properties": {"category": {"type": "string", "enum": names}},
        "required": ["category"],
    }
    prompt = (
        f'What kind of product is "{product}"? Choose one: {", ".join(names)}. '
        'Choose "other" if none fits.'
    )
    try:
        category = summarizer.ask(prompt, schema).get("category")
    except summarizer.AIError as error:
        print(f"  Could not tell the product type, using general headings: {error}")
        return "other"
    if category not in config.CATEGORY_TOPICS:
        category = "other"
    storage.save_category(product, category)
    return category


def use_category(product):
    """Set the report headings for this product."""
    category = find_category(product)
    config.TOPICS = config.CATEGORY_TOPICS[category]
    config.CATEGORY = "product" if category == "other" else category
    print(f"Product type: {category}")
