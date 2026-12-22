"""B4 uses only the question and a public catalog within the allowed corpus."""

import re
from codal_rag.retrieval.scope import canonical


def analyze(question, catalog):
    q = canonical(question)
    years = set(re.findall(r"(?<!\d)(?:13|14|19|20)\d{2}(?!\d)", q))
    dates = re.findall(r"(?:13|14|19|20)\d{2}[/.-]\d{1,2}[/.-]\d{1,2}", q)
    relative = any(
        x in q
        for x in (
            "سال قبل",
            "سال گذشته",
            "سال پیش",
            "دوره قبل",
            "previous year",
            "prior year",
            "last year",
        )
    )
    anchored = relative and len(years) == 1
    if anchored:
        years.add(str(int(next(iter(years))) - 1))
    names = {}
    periods = set()
    for doc in catalog:
        for name in [doc["company"], doc["symbol"], *doc.get("aliases", [])]:
            if name and re.search(
                r"(?<!\w)" + re.escape(canonical(name)) + r"(?!\w)", q
            ):
                names.setdefault(canonical(name), set()).add(doc["company_id"])
        period = canonical(doc["financial_period"])
        if period and period in q:
            periods.add(period)
    companies = set().union(*names.values())
    confident = (
        bool(companies)
        and all(len(c) == 1 for c in names.values())
        and (not relative or anchored)
    )
    multi = any(
        x in q
        for x in (
            "مقایسه",
            "روند",
            "چند سال",
            "سال های",
            "در مقایسه",
            "compare",
            "versus",
            " vs ",
            "year over year",
        )
    )
    if multi and len(years) == 1 and len(companies) == 1:
        confident = False
    selected = [
        d
        for d in catalog
        if d["company_id"] in companies
        and (not years or canonical(d["financial_year"]) in years)
        and (
            not periods or len(years) > 1 or canonical(d["financial_period"]) in periods
        )
    ]
    if not companies <= {d["company_id"] for d in selected} or not years <= {
        canonical(d["financial_year"]) for d in selected
    }:
        confident = False
    return dict(
        names=sorted(names),
        years=sorted(years),
        periods=sorted(periods),
        dates=dates,
        relative=relative,
        multiple=multi or len(companies) > 1 or len(years) > 1,
        topics=[
            x
            for x in (
                "revenue",
                "debt",
                "margin",
                "profit",
                "loss",
                "cash flow",
                "سود",
                "فروش",
                "سرمایه",
                "بدهی",
                "نقدینگی",
                "ریسک",
                "هزینه",
                "تولید",
                "درآمد",
                "ارز",
            )
            if x in q
        ],
        policy="predicted" if confident else "allowed_fallback",
        document_ids=sorted(
            d["document_id"] for d in (selected if confident else catalog)
        ),
    )
