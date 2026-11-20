"""Filters change the ORDER of ranked candidates, never their match %."""
import math

LEVELS = ("any", "fresher", "experienced")


def available_sectors(results):
    """Sectors that actually appear among the ranked candidates."""
    found = set()
    for r in results:
        found.update(r["profile"].get("sectors") or [])
    return sorted(found)


def parse_filters(args, sectors_available):
    """Read and validate the filter choices from the page address."""
    level = args.get("level", "any")
    if level not in LEVELS:
        level = "any"
    chosen = [s for s in args.getlist("sector") if s in sectors_available]
    if level != "experienced":
        chosen = []                       # sectors only apply to experienced
    return {"level": level, "sectors": chosen, "active": level != "any"}


def fit_tier(profile, flt):
    """0 = meets the filters, 1 = could not be told, 2 = does not meet."""
    if flt["level"] == "any":
        return 0
    level = profile.get("level")
    if level == "unknown":
        return 1
    if level != flt["level"]:
        return 2
    if flt["level"] == "experienced" and flt["sectors"]:
        candidate = profile.get("sectors") or []
        if not candidate:
            return 1
        return 0 if set(candidate) & set(flt["sectors"]) else 2
    return 0


FIT_LABELS = {0: "matches", 1: "unclear", 2: "no match"}


def apply_filters(results, flt):
    """Return copies of the results in the new order, with a 'fit' label."""
    ordered = []
    for r in results:
        item = dict(r)
        item["fit_tier"] = fit_tier(r["profile"], flt)
        item["fit"] = FIT_LABELS[item["fit_tier"]]
        ordered.append(item)

    def sort_key(item):
        years = math.floor(item["profile"].get("experience_years") or 0)
        if flt["level"] == "experienced":
            # whole years count as equal, then the skills match decides
            return (item["fit_tier"], -years, -item["score"], item["file"])
        return (item["fit_tier"], -item["score"], item["file"])

    ordered.sort(key=sort_key)
    return ordered