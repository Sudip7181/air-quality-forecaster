# India's official bands for a day's average PM2.5: (upper limit in µg/m³, name, advice).
BANDS = [
    (30, "Good", "Little or no risk."),
    (60, "Satisfactory", "Sensitive people may feel minor discomfort."),
    (90, "Moderate", "People with asthma, lung or heart disease may feel discomfort."),
    (120, "Poor", "Most people may feel discomfort after long exposure."),
    (250, "Very poor", "Long exposure can cause breathing illness."),
    (float("inf"), "Severe", "Affects healthy people, and seriously affects those with existing illness."),
]


def band_for(value):
    for limit, name, advice in BANDS:
        if round(value) <= limit:
            return {"name": name, "advice": advice}
