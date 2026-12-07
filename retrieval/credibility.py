"""Domain credibility: a prior in [0, 1] on how much to trust a page, from its URL alone.

This is a heuristic, not a judgement of any single page: a .gov page can be
wrong and a blog can be right. It's used to pick which copy of a duplicated
passage to keep, is shown to the agents next to each passage, and fills
Evidence.domain_score. It never decides a verdict on its own.
"""
from urllib.parse import urlparse

DEFAULT_SCORE = 0.5

# matched against the end of the hostname, longest match wins
DOMAIN_SCORES = {
    # intergovernmental and official statistics
    "who.int": 0.9, "un.org": 0.9, "europa.eu": 0.9, "worldbank.org": 0.85, "imf.org": 0.85,
    # journals, publishers and indexes of peer-reviewed work
    "nature.com": 0.85, "science.org": 0.85, "thelancet.com": 0.85, "nejm.org": 0.85, "bmj.com": 0.85,
    "cell.com": 0.85, "sciencedirect.com": 0.8, "springer.com": 0.8, "wiley.com": 0.8, "plos.org": 0.8,
    "pubmed.ncbi.nlm.nih.gov": 0.85, "arxiv.org": 0.65,  # preprints: not peer reviewed
    # reference works
    "britannica.com": 0.8, "wikipedia.org": 0.7,
    # wire services and news organisations with corrections policies
    "reuters.com": 0.8, "apnews.com": 0.8, "bbc.co.uk": 0.75, "bbc.com": 0.75, "npr.org": 0.75,
    "nytimes.com": 0.75, "theguardian.com": 0.75, "washingtonpost.com": 0.75, "ft.com": 0.75,
    "economist.com": 0.75,
    # user-generated content: anyone can post, nobody checks
    "reddit.com": 0.25, "quora.com": 0.25, "medium.com": 0.3, "substack.com": 0.3, "blogspot.com": 0.3,
    "wordpress.com": 0.3, "tumblr.com": 0.25, "pinterest.com": 0.2, "facebook.com": 0.25,
    "x.com": 0.25, "twitter.com": 0.25, "tiktok.com": 0.2, "youtube.com": 0.3, "answers.com": 0.2,
}

# government, military and academic hosts; checked after the named domains
SUFFIX_SCORES = {
    ".gov": 0.9, ".mil": 0.85, ".edu": 0.8, ".int": 0.85,
}
# second-level suffixes used by other countries (gov.uk, ac.jp, edu.vn ...)
COUNTRY_SECOND_LEVEL = {"gov": 0.9, "go": 0.85, "ac": 0.8, "edu": 0.8}


def domain_score(url: str) -> float:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    if not host:
        return DEFAULT_SCORE

    matches = [d for d in DOMAIN_SCORES if host == d or host.endswith("." + d)]
    if matches:
        return DOMAIN_SCORES[max(matches, key=len)]
    for suffix, score in SUFFIX_SCORES.items():
        if host.endswith(suffix):
            return score
    labels = host.split(".")
    if len(labels) >= 2 and len(labels[-1]) == 2 and labels[-2] in COUNTRY_SECOND_LEVEL:
        return COUNTRY_SECOND_LEVEL[labels[-2]]
    return DEFAULT_SCORE
