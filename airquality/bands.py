"""India's official bands for a day's average PM2.5, used by the dashboard and the alerts."""

# (upper limit in µg/m³, name, advice). The name also picks the colour in dashboard.css.
BANDS = [
    (30, "Good", "Little or no risk."),
    (60, "Satisfactory", "Sensitive people may feel minor discomfort."),
    (90, "Moderate", "People with asthma, lung or heart disease may feel discomfort."),
    (120, "Poor", "Most people may feel discomfort after long exposure."),
    (250, "Very poor", "Long exposure can cause breathing illness."),
    (float("inf"), "Severe", "Affects healthy people, and seriously affects those with existing illness."),
]
SCALE_END = 500  # the scale has to stop somewhere, so higher values sit at its end


def slug(name):
    return name.lower().replace(" ", "-")


def band_for(value):
    for limit, name, advice in BANDS:
        if round(value) <= limit:
            return {"name": name, "advice": advice, "slug": slug(name)}


def scale():
    """The bands with their ranges as text, for the colour key."""
    rows, lower = [], 0
    for limit, name, _ in BANDS:
        text = f"{lower}–{limit}" if limit != float("inf") else f"over {lower - 1}"
        rows.append({"name": name, "slug": slug(name), "range": text})
        lower = limit + 1
    return rows


def scale_position(value):
    """Where a value sits on a scale of six equally wide bands, from 0 to 100 (%)."""
    lower = 0
    for index, (limit, _, _) in enumerate(BANDS):
        upper = min(limit, SCALE_END)
        if value <= upper or index == len(BANDS) - 1:
            inside = min((value - lower) / (upper - lower), 1)
            return round((index + inside) / len(BANDS) * 100, 1)
        lower = limit
