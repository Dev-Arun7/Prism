"""The steps of the program, in order."""

import argparse

from prism import categories, config, fact_check, storage
from prism.ai import summarizer
from prism.report import build_report
from prism.sources import websites, youtube, youtube_comments, youtube_search


def read_input(path):
    """Return (product name, video count, article count, links) from the input file."""
    product, count, links = "", config.VIDEO_COUNT, []
    articles = config.ARTICLE_COUNT
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, value = line.partition(":")
        name = name.strip().lower()  # allows "Product : x"
        if name == "product":
            product = value.strip()
        elif name == "videos":
            if value.strip().isdigit() and int(value) > 0:
                count = int(value)
            else:
                print(f"'videos' must be a number like 3, using {count}")
        elif name == "articles":
            if value.strip().isdigit():
                articles = int(value)
            else:
                print(f"'articles' must be a number like 2, using {articles}")
        else:
            links.append(line)
    return product, count, articles, links


def collect_reviews(links, limit=None):
    """Get a transcript for every link (saved ones are reused).

    With a limit, stop after that many transcripts.
    """
    reviews, seen = [], set()
    for link in links:
        if limit and len(reviews) >= limit:
            break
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


def search_reviews(product, count, new_search):
    """Search YouTube and get transcripts until we have `count` of them."""
    print("  Getting videos")
    saved = [] if new_search else storage.load_search(product)
    if len(saved) >= count:
        print("  Using the videos picked last time (add --new to search again)")
        return collect_reviews(saved, count)

    try:
        videos = youtube_search.find_videos(product)
    except youtube_search.SearchError as error:
        print(f"  Search failed: {error}")
        return collect_reviews(saved, count)  # use earlier picks, if any
    print(f"  Found {len(videos)} possible videos")
    titles = {video["id"]: video["title"] for video in videos}
    # Videos picked before come first, so finished work is reused
    links = saved + [f"https://www.youtube.com/watch?v={video['id']}" for video in videos]
    reviews = collect_reviews(links, count)

    for review in reviews:
        print(f"  Picked: {titles.get(review.id, review.url)}")
    if len(reviews) < count:
        print(f"  Only {len(reviews)} of {count} videos had a usable transcript")
    storage.save_search(product, [review.url for review in reviews])
    return reviews


def collect_articles(links, limit):
    """Get the text of articles until we have `limit` of them."""
    articles = []
    for link in links:
        if len(articles) >= limit:
            break
        article = storage.load_review(websites.article_id(link))
        if not article:
            try:
                article = websites.fetch_article(link)
            except websites.WebsiteError as error:
                print(f"  Skipped {websites.site_of(link)}: {error}")
                continue
            storage.save_review(article)
        print(f"  Article ready: {websites.site_of(link)}")
        articles.append(article)
    return articles


def search_articles(product, count, new_search):
    """Search the web for review articles (earlier picks are reused)."""
    print("  Getting articles")
    key = f"articles {product}"
    saved = [] if new_search else storage.load_search(key)
    if len(saved) >= count:
        return collect_articles(saved, count)
    try:
        found = websites.find_articles(product)
    except websites.WebsiteError as error:
        print(f"  Website search failed: {error}")
        return collect_articles(saved, count)
    links = saved + [link for link in found if link not in saved]
    articles = collect_articles(links, count)
    storage.save_search(key, [article.url for article in articles])
    return articles


def read_arguments(arguments):
    parser = argparse.ArgumentParser(description="Summarise reviews of a product.")
    parser.add_argument("product", nargs="*",
                        help="product to search for; leave empty to use input.txt")
    parser.add_argument("--videos", type=int,
                        help=f"how many videos to pick (default: {config.VIDEO_COUNT})")
    parser.add_argument("--articles", type=int,
                        help=f"how many articles to read (default: {config.ARTICLE_COUNT})")
    parser.add_argument("--new", action="store_true",
                        help="search again instead of using the last picks")
    options = parser.parse_args(arguments)
    if options.videos is not None and options.videos < 1:
        parser.error("--videos must be 1 or more")
    return options


def collect_comments(reviews, product):
    """Get the comments of every video (saved ones are reused)."""
    print("  Getting comments")
    if not config.USE_COMMENTS:
        return []
    collected = []
    for review in reviews:
        comments = storage.load_review(f"{review.id}_comments")
        if not comments:
            try:
                comments = youtube_comments.fetch_comments(review.id, product)
            except youtube_comments.CommentsError as error:
                print(f"  No comments for {review.id}: {error}")
                continue
            if not comments:
                print(f"  No useful comments for {review.id}")
                continue
            storage.save_review(comments)
        print(f"  Comments ready: {review.id}")
        collected.append(comments)
    return collected


def found_something(analysis):
    return any(analysis[name] for name in summarizer.CATEGORIES)


def analyse_reviews(reviews, product):
    """Step 2: find pros, cons and issues in every review."""
    done, analyses = [], []
    for review in reviews:
        print(f"  {review.id}")
        # Saved per product, because the answer depends on the product name
        key = f"{review.id}_{''.join(c for c in product.lower() if c.isalnum())}"
        result = storage.load_analysis(key)
        if result is None or not found_something(result):
            try:
                result = summarizer.analyse(review, product)
            except summarizer.AIError as error:
                print(f"    Skipped: {error}")
                continue
            if not found_something(result):
                print("    nothing about the product found, leaving it out")
                continue
            storage.save_analysis(key, result)
        done.append(review)
        analyses.append(result)
    return done, analyses


def main(arguments=None):
    options = read_arguments(arguments)
    product = " ".join(options.product).strip()
    count, article_count, links = config.VIDEO_COUNT, config.ARTICLE_COUNT, []
    if not product:
        product, count, article_count, links = read_input(config.INPUT_FILE)
    if not product:
        print(f"Add a line like 'product: Tata Tiago' to {config.INPUT_FILE}")
        return
    count = options.videos or count  # --videos wins over the file
    if options.articles is not None:
        article_count = options.articles

    categories.use_category(product)

    # Links you give yourself are used instead of searching
    video_links = [link for link in links if youtube.get_video_id(link)]
    web_links = [link for link in links if link not in video_links]

    print("Step 1: Getting transcripts and articles")
    if video_links:
        reviews = collect_reviews(video_links)
    else:
        reviews = search_reviews(product, count, options.new)
    if web_links:
        articles = collect_articles(web_links, len(web_links))
    else:
        articles = search_articles(product, article_count, options.new) if article_count else []
    if not reviews and not articles:
        print("No reviews found, so there is nothing to summarise.")
        return

    comments = collect_comments(reviews, product)

    print("Step 2: Reading reviews with AI (this can be slow)")
    reviews, analyses = analyse_reviews(reviews + articles, product)
    if not reviews:
        print("No review could be analysed.")
        return

    comment_analyses = []
    if comments:
        print("  Reading comments")
        comments, comment_analyses = analyse_reviews(comments, product)

    # Remove numbers and product names that are not in the original text
    analyses = [fact_check.clean(a, r.text, product) for r, a in zip(reviews, analyses)]
    comment_analyses = [
        fact_check.clean(a, r.text, product) for r, a in zip(comments, comment_analyses)
    ]

    print("Step 3: Writing the report")
    report = build_report(product, reviews, analyses, comment_analyses)

    path = storage.save_report(product, report)
    print(f"\n{report}\nSaved to {path}")
    return path
