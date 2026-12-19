"""Frequency-ordered 2-step Tamil Uyir-Mei phonetic scanning matrix builder."""

from __future__ import annotations

from app.models.language import TamilCell, TamilConsonantGroup, TamilMatrixResponse

PULLI = "\u0BCD"

UYIR_SPECS: list[tuple[str, str, str]] = [
    ("அ", "a", ""),
    ("ஆ", "aa", "\u0BBE"),
    ("இ", "i", "\u0BBF"),
    ("ஈ", "ii", "\u0BC0"),
    ("உ", "u", "\u0BC1"),
    ("ஊ", "uu", "\u0BC2"),
    ("எ", "e", "\u0BC6"),
    ("ஏ", "ee", "\u0BC7"),
    ("ஐ", "ai", "\u0BC8"),
    ("ஒ", "o", "\u0BCA"),
    ("ஓ", "oo", "\u0BCB"),
    ("ஔ", "au", "\u0BCC"),
]

# Grouped by frequency in everyday Tamil AAC communication to minimize scan cycles
MEI_GROUPS_SPEC: list[tuple[str, str, str, list[tuple[str, str]]]] = [
    (
        "grp_core_high",
        "High-Frequency Core",
        "அதிக பயன்பாடு",
        [("க", "k"), ("த", "th"), ("ப", "p"), ("ம", "m"), ("ந", "n"), ("வ", "v")],
    ),
    (
        "grp_common_mid",
        "Common Consonants",
        "பொது மெய்",
        [("ர", "r"), ("ல", "l"), ("ன", "n2"), ("ட", "t"), ("ச", "ch"), ("ய", "y")],
    ),
    (
        "grp_secondary",
        "Secondary Consonants",
        "பிற மெய்",
        [("ள", "lh"), ("ற", "rr"), ("ண", "nh"), ("ழ", "zh"), ("ங", "ng"), ("ஞ", "nj")],
    ),
]


def build_tamil_uyir_mei_matrix() -> TamilMatrixResponse:
    """Build the complete 247-letter 2-step Tamil Uyir-Mei scanning matrix."""
    uyir_vowels = [
        TamilCell(cell_id=f"uyir_{translit}", glyph=glyph, transliteration=translit, kind="uyir")
        for glyph, translit, _ in UYIR_SPECS
    ]
    aytham = TamilCell(cell_id="aytham", glyph="ஃ", transliteration="ak", kind="aytham")

    mei_groups: list[TamilConsonantGroup] = []
    expansions: dict[str, list[TamilCell]] = {}

    for rank, (group_id, label_en, label_ta, consonants) in enumerate(MEI_GROUPS_SPEC, start=1):
        base_cells: list[TamilCell] = []
        for base_glyph, base_translit in consonants:
            base_cell_id = f"mei_{base_translit}"
            base_cells.append(
                TamilCell(
                    cell_id=base_cell_id,
                    glyph=base_glyph,
                    transliteration=f"{base_translit}a",
                    kind="mei_base",
                )
            )
            # Build Level-2 expansion: pure Mei (with pulli) + 12 Uyir-Mei forms + Back control
            forms: list[TamilCell] = [
                TamilCell(
                    cell_id=f"{base_cell_id}_pulli",
                    glyph=f"{base_glyph}{PULLI}",
                    transliteration=base_translit,
                    kind="pulli",
                )
            ]
            for _, vowel_translit, matra in UYIR_SPECS:
                forms.append(
                    TamilCell(
                        cell_id=f"{base_cell_id}_{vowel_translit}",
                        glyph=f"{base_glyph}{matra}",
                        transliteration=f"{base_translit}{vowel_translit}",
                        kind="uyir_mei",
                    )
                )
            forms.append(
                TamilCell(
                    cell_id=f"{base_cell_id}_back",
                    glyph="← Back",
                    transliteration="back",
                    kind="control",
                )
            )
            expansions[base_glyph] = forms

        mei_groups.append(
            TamilConsonantGroup(
                group_id=group_id,
                label_en=label_en,
                label_ta=label_ta,
                priority_rank=rank,
                base_consonants=base_cells,
            )
        )

    control_cells = [
        TamilCell(cell_id="ctrl_space", glyph="Space / இடைவெளி", transliteration="space", kind="control"),
        TamilCell(cell_id="ctrl_backspace", glyph="Backspace / நீக்கு", transliteration="backspace", kind="control"),
        TamilCell(cell_id="ctrl_undo", glyph="Undo / செயல்தவிர்", transliteration="undo", kind="control"),
        TamilCell(cell_id="ctrl_back", glyph="← Back / பின்செல்", transliteration="back", kind="control"),
    ]

    return TamilMatrixResponse(
        uyir_vowels=uyir_vowels,
        aytham=aytham,
        mei_groups=mei_groups,
        uyir_mei_expansions=expansions,
        control_cells=control_cells,
    )
