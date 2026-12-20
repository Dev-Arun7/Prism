"""The steps of the program, in order."""

from prism import config, storage
from prism.ai import summarizer
from prism.report import build_report
from prism.sources import youtube


def read_links(path):
    """Return (product name, list of links) from the links file."""
    product, links = "", []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("product:"):
            product = line.split(":", 1)[1].strip()
        else:
            links.append(line)
    return product, links


def collect_reviews(links):
    """Step 1: get a transcript for every link (saved ones are reused)."""
    reviews, seen = [], set()
    for link in links:
        video_id = youtube.get_video_id(link)
        if not video_id:
            print(f"  Skipped, not a YouTube link: {link}")
            continue
        if video_id in seen:
            continue
        seen.add(video_id)

        review = storage.load_review(video_id)
        if review:
            print(f"  Already saved: {video_id}")
        else:
            try:
                review = youtube.fetch_review(video_id)
            except Exception as error:  # one bad video must not stop the others
                print(f"  Skipped {video_id}: {str(error).strip()}")
                continue
            storage.save_review(review)
            print(f"  Downloaded: {video_id}")
        reviews.append(review)
    return reviews


def analyse_reviews(reviews, product):
    """Step 2: find pros, cons and issues in every review."""
    done, analyses = [], []
    for review in reviews:
        print(f"  {review.id}")
        # Saved per product, because the answer depends on the product name
        key = f"{review.id}_{''.join(c for c in product.lower() if c.isalnum())}"
        result = storage.load_analysis(key)
        if result is None:
            try:
                result = summarizer.analyse(review, product)
            except summarizer.AIError as error:
                print(f"    Skipped: {error}")
                continue
            storage.save_analysis(key, result)
        done.append(review)
        analyses.append(result)
    return done, analyses


def main():
    product, links = read_links(config.LINKS_FILE)
    if not product or not links:
        print(f"Add a 'product:' line and some YouTube links to {config.LINKS_FILE}")
        return

    print("Step 1: Getting transcripts")
    reviews = collect_reviews(links)
    if not reviews:
        print("No transcripts, so there is nothing to summarise.")
        return

    print("Step 2: Reading reviews with AI (this can be slow)")
    reviews, analyses = analyse_reviews(reviews, product)
    if not reviews:
        print("No review could be analysed.")
        return

    print("Step 3: Writing the report")
    report = build_report(product, reviews, analyses)

    path = storage.save_report(product, report)
    print(f"\n{report}\nSaved to {path}")
