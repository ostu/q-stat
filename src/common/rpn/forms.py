"""Definitions of the 2-ТП (отходы) forms as published by Rosprirodnadzor: column layouts by graph number, metric
definitions (stock / flow, unit), methodology versions by reporting year and header checks.

Layouts are identified by the number of numbered graphs in the «А Б В 1 2 3 …» row of each file, never by the year
alone; a file with another layout stops the build.
"""
from __future__ import annotations

UNIT = "т"            # all published values are tonnes (ОКЕИ 168); section II 2020+ states no unit — see METHODOLOGY

# section I and «по видам ФККО»: graph number → key
LAYOUT_18 = {1: "stock_start", 2: "generated", 3: "received_total", 4: "received_import", 5: "processed", 6: "utilised", 7: "recycled",
             8: "utilised_after_processing", 9: "neutralised", 10: "tko_to_regop", 11: "transfer_processing", 12: "transfer_utilisation",
             13: "transfer_neutralisation", 14: "transfer_storage", 15: "transfer_burial", 16: "placed_storage", 17: "placed_burial",
             18: "stock_end"}
LAYOUT_29 = {1: "stock_start", 2: "generated", 3: "received_total", 4: "received_other_subjects", 5: "received_import",
             6: "received_own_objects", 7: "received_own_objects_other_subjects", 8: "generated_after_processing", 9: "processed",
             10: "utilised", 11: "recycled", 12: "utilised_after_processing", 13: "neutralised", 14: "tko_to_regop",
             15: "transfer_processing", 16: "transfer_processing_other_subjects", 17: "transfer_utilisation",
             18: "transfer_utilisation_other_subjects", 19: "transfer_neutralisation", 20: "transfer_neutralisation_other_subjects",
             21: "transfer_storage", 22: "transfer_storage_other_subjects", 23: "transfer_burial", 24: "transfer_burial_other_subjects",
             25: "transfer_own_objects", 26: "transfer_own_objects_other_subjects", 27: "placed_storage", 28: "placed_burial", 29: "stock_end"}
LAYOUTS = {18: LAYOUT_18, 29: LAYOUT_29}

HEADER_CHECK = {"stock_start": r"наличие отходов на начало", "generated": r"образование отходов за отчетный год", "processed": r"обработано",
                "utilised": r"утилизировано", "neutralised": r"обезврежено", "stock_end": r"наличие отходов на конец"}

# metric definitions (section I / ФККО). kind: stock = amount at a date; flow = amount during the year
METRICS = {
    "stock_start": {"kind": "stock", "ru": "Наличие отходов на начало года", "en": "Waste stock at the start of the year"},
    "generated": {"kind": "flow", "ru": "Образование отходов за год", "en": "Waste generated in the year"},
    "received_total": {"kind": "flow", "ru": "Поступление от других хозяйствующих субъектов", "en": "Received from other entities"},
    "received_own_objects": {"kind": "flow", "ru": "Поступление с собственных объектов", "en": "Received from own facilities", "from": 2020},
    "generated_after_processing": {"kind": "flow", "ru": "Образовано после обработки других видов отходов", "en": "Generated after processing of other waste", "from": 2020},
    "processed": {"kind": "flow", "ru": "Обработано", "en": "Processed"},
    "utilised": {"kind": "flow", "ru": "Утилизировано", "en": "Utilised"},
    "recycled": {"kind": "flow", "ru": "Утилизировано для повторного применения (рециклинг)", "en": "Utilised for reuse (recycling)"},
    "neutralised": {"kind": "flow", "ru": "Обезврежено", "en": "Neutralised"},
    "tko_to_regop": {"kind": "flow", "ru": "Передано ТКО региональному оператору", "en": "MSW transferred to the regional operator"},
    "transfer_processing": {"kind": "flow", "ru": "Передано для обработки", "en": "Transferred for processing"},
    "transfer_utilisation": {"kind": "flow", "ru": "Передано для утилизации", "en": "Transferred for utilisation"},
    "transfer_neutralisation": {"kind": "flow", "ru": "Передано для обезвреживания", "en": "Transferred for neutralisation"},
    "transfer_storage": {"kind": "flow", "ru": "Передано для хранения", "en": "Transferred for storage"},
    "transfer_burial": {"kind": "flow", "ru": "Передано для захоронения", "en": "Transferred for burial"},
    "transfer_own_objects": {"kind": "flow", "ru": "Передано на собственные объекты", "en": "Transferred to own facilities", "from": 2020},
    "placed_storage": {"kind": "flow", "ru": "Размещено: хранение", "en": "Placed: storage"},
    "placed_burial": {"kind": "flow", "ru": "Размещено: захоронение", "en": "Placed: burial"},
    "stock_end": {"kind": "stock", "ru": "Наличие отходов на конец года", "en": "Waste stock at the end of the year"},
}
TRANSFERS = ["transfer_processing", "transfer_utilisation", "transfer_neutralisation", "transfer_storage", "transfer_burial"]

# section II (ТКО; regional operators and operators handling ТКО)
S2_COLUMNS = [("stock_start", r"наличие на начало"), ("generated", r"образован"), ("processing", r"на обработку"),
              ("neutralisation", r"на обезвреживание"), ("utilisation", r"на утилизацию"), ("burial", r"на захоронение"),
              ("stock_end", r"на конец")]
S2_METRICS = {
    "stock_start": {"kind": "stock", "ru": "Наличие ТКО на начало периода", "en": "MSW stock at the start of the period", "from": 2020},
    "generated": {"kind": "flow", "ru": "Образование ТКО за год", "en": "MSW generated in the year"},
    "processing": {"kind": "flow", "ru": "Направлено на обработку", "en": "Sent for processing"},
    "neutralisation": {"kind": "flow", "ru": "Направлено на обезвреживание", "en": "Sent for neutralisation", "from": 2020},
    "utilisation": {"kind": "flow", "ru": "Направлено на утилизацию", "en": "Sent for utilisation"},
    "burial": {"kind": "flow", "ru": "Направлено на захоронение", "en": "Sent for burial", "from": 2020},
    "stock_end": {"kind": "stock", "ru": "Накоплено на конец периода", "en": "MSW accumulated at the end of the period", "from": 2020},
}

# methodology versions by reporting year (from the files and the source page; no assumptions beyond them)
METHODOLOGY = {
    2019: {"form_s1": "18 граф", "form_s2": "3 графы, только региональные операторы", "order": "не указан в источнике",
           "notes_ru": "Раздел II за 2019 г. содержит только образование, направление на обработку и на утилизацию ТКО (данные региональных операторов)",
           "notes_en": "Section II for 2019 has only MSW generated, sent for processing and for utilisation (regional operators only)"},
    2020: {"form_s1": "29 граф", "form_s2": "7 граф, региональные операторы и операторы", "order": "приказ Росстата от 09.10.2020 № 627",
           "notes_ru": "Из образованных ТКО выделены отходы, образованные после обработки ТКО; Дагестан — раздел II не представлен",
           "notes_en": "Waste generated after MSW processing separated from MSW generated; Dagestan — section II not submitted"},
    2021: {"form_s1": "29 граф", "form_s2": "7 граф", "order": "приказ Росстата от 09.10.2020 № 627", "notes_ru": "", "notes_en": ""},
    2022: {"form_s1": "29 граф", "form_s2": "7 граф", "order": "приказ Росстата от 09.10.2020 № 627", "notes_ru": "", "notes_en": ""},
    2023: {"form_s1": "29 граф", "form_s2": "7 граф", "order": "приказ Росстата от 09.10.2020 № 627", "notes_ru": "", "notes_en": ""},
    2024: {"form_s1": "29 граф", "form_s2": "7 граф", "order": "приказ Росстата от 09.10.2020 № 627", "notes_ru": "", "notes_en": ""},
    2025: {"form_s1": "29 граф", "form_s2": "7 граф", "order": "приказ Росстата от 06.11.2025 № 614", "notes_ru": "", "notes_en": ""},
}


def balance_residual(v: dict) -> float | None:
    """Section I identity (Primorye closes to 0 in 2020–2025):
    stock_end = stock_start + generated + received_total + received_own_objects + generated_after_processing
                − processed − utilised − neutralised − tko_to_regop − Σ transfers (totals) − transfer_own_objects − placed_burial.
    Storage stays in the stock. Sub-columns («из них …») are never added."""
    if v.get("stock_start") is None or v.get("stock_end") is None:
        return None
    g = lambda k: v.get(k) or 0.0  # noqa: E731
    inflow = g("generated") + g("received_total") + g("received_own_objects") + g("generated_after_processing")
    outflow = g("processed") + g("utilised") + g("neutralised") + g("tko_to_regop") + sum(g(k) for k in TRANSFERS) + \
        g("transfer_own_objects") + g("placed_burial")
    return v["stock_end"] - (v["stock_start"] + inflow - outflow)
