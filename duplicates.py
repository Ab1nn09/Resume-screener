"""Duplicate detection: finds copies of the same resume in one batch."""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DUPLICATE_THRESHOLD = 0.90      # text similarity at or above this = duplicate
PLACEHOLDER_EMAILS = {"email@example.com", "name@example.com",
                      "user@example.com", "your@email.com",
                      "example@example.com", "yourname@email.com"}


def _phone_key(phone):
    digits = re.sub(r"\D", "", phone or "")
    return digits[-10:] if len(digits) >= 10 else None


def _email_key(email):
    email = (email or "").lower()
    return None if not email or email in PLACEHOLDER_EMAILS else email


def find_duplicates(texts, profiles, threshold=DUPLICATE_THRESHOLD):
    """Return {index: (original_index, similarity, reason)} for every copy.

    The earliest uploaded resume of a group is the original and stays in the
    ranking. All later copies are returned here.
    """
    n = len(texts)
    if n < 2:
        return {}
    try:
        sims = cosine_similarity(
            TfidfVectorizer(stop_words="english").fit_transform(texts))
    except ValueError:                      # no usable words at all
        return {}

    emails = [_email_key(p.get("email")) for p in profiles]
    phones = [_phone_key(p.get("phone")) for p in profiles]

    def pair_reason(i, j):
        if sims[i][j] >= 0.999:
            return "identical text"
        if emails[i] and emails[i] == emails[j]:
            return "same email address"
        if phones[i] and phones[i] == phones[j]:
            return "same phone number"
        if sims[i][j] >= threshold:
            return "very similar text"
        return None

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(n):
        for j in range(i + 1, n):
            if pair_reason(i, j):
                ri, rj = find(i), find(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)   # earliest stays the root

    result = {}
    for i in range(n):
        original = find(i)
        if original != i:
            reason = pair_reason(i, original) or "linked through another copy"
            result[i] = (original, float(sims[i][original]), reason)
    return result