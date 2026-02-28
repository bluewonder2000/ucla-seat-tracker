"""
Computational and Systems Biology (CaSB) upper-division course catalog.

Sourced from the CaSB undergraduate orientation packet (effective Spring 2024+).

`chem_14c` flag is True for every course highlighted green in the PDF:
"Anything highlighted in green REQUIRES Chem 14C."

In the PDF, the entire Bioinformatics Track table is highlighted green,
making ALL its courses Chem 14C-dependent.  The Biochemistry life-science
electives (CHEM 153A/B) are also Chem 14C prerequisites by nature.
"""

# ── Methodology Core (7 courses required of all tracks) ──────────────────────

METHODOLOGY_CORE = [
    {
        "subject": "C&S BIO", "number": "M184",
        "title": "Gateway I – Intro & Survey",
        "note": "Also listed as COM SCI M184 / BIOENGR M184",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "185",
        "title": "Gateway II – Research Topics",
        "chem_14c": False,
    },
    {
        "subject": "STATS", "number": "100A",
        "title": "Probability",
        "note": "Or MATH 170E / EC ENGR 131A",
        "chem_14c": False,
    },
    {
        "subject": "STATS", "number": "100B",
        "title": "Statistics",
        "note": "Or BIOSTATS 100A",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "M150",
        "title": "Biological Modeling",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "199",
        "title": "Capstone: Research (Option 1A – pair with M187)",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "M187",
        "title": "Capstone: Seminar (Options 1B / 3B)",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "198A",
        "title": "Capstone: Research A (Option 2A – pair with 198B)",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "198B",
        "title": "Capstone: Research B (Option 2B)",
        "chem_14c": False,
    },
    {
        "subject": "C&S BIO", "number": "195",
        "title": "Capstone: Internship / External Research (Option 3A – pair with M187)",
        "chem_14c": False,
    },
]

# ── Bioinformatics Track ──────────────────────────────────────────────────────
# ⚠️  ENTIRE TRACK IS HIGHLIGHTED GREEN IN THE PDF → ALL REQUIRE CHEM 14C ⚠️
# Structure: pick 1 from Group A, 2 from Group A+B, 2 Life Science electives.

BIOINFORMATICS_TRACK = [
    {
        "subject": "COM SCI", "number": "CM121",
        "title": "Introduction to Bioinformatics",
        "chem_14c": True,
    },
    {
        "subject": "COM SCI", "number": "CM122",
        "title": "Algorithms in Bioinformatics",
        "chem_14c": True,
    },
    {
        "subject": "COM SCI", "number": "CM124",
        "title": "Computational Genetics",
        "chem_14c": True,
    },
    {
        "subject": "EE BIOL", "number": "C135",
        "title": "Ecological Modeling",
        "chem_14c": True,
    },
    {
        "subject": "MCD BIO", "number": "CM156",
        "title": "Biochemistry and Molecular Biology (Bioinformatics)",
        "chem_14c": True,
    },
    {
        "subject": "MCD BIO", "number": "187AL",
        "title": "Laboratory in Computational Biology",
        "chem_14c": True,
    },
    {
        "subject": "PHYSCI", "number": "125",
        "title": "Integrative Biology",
        "chem_14c": True,
    },
    {
        "subject": "STATS", "number": "M254",
        "title": "Statistical Methods in Computational Biology",
        "chem_14c": True,
    },
]

# ── Biological Data Sciences Track ───────────────────────────────────────────
# Pick 3 from list (at most 2 from MATH), plus 2 Life Science electives.

BIOLOGICAL_DATA_SCIENCES_TRACK = [
    {
        "subject": "COM SCI", "number": "CM124",
        "title": "Computational Genetics",
        "note": "Or COM SCI M226",
        "chem_14c": False,
    },
    {
        "subject": "COM SCI", "number": "M146",
        "title": "Introduction to Machine Learning",
        "note": "Or STATS C161 / MATH 156",
        "chem_14c": False,
    },
    {
        "subject": "COM SCI", "number": "161",
        "title": "Artificial Intelligence",
        "chem_14c": False,
    },
    {
        "subject": "COM SCI", "number": "168",
        "title": "Introduction to Computer Networks",
        "chem_14c": False,
    },
    {
        "subject": "COM SCI", "number": "180",
        "title": "Algorithms and Complexity",
        "note": "Or MATH 182",
        "chem_14c": False,
    },
    {
        "subject": "EC ENGR", "number": "C143A",
        "title": "Neural Signal Processing",
        "chem_14c": False,
    },
    {
        "subject": "EC ENGR", "number": "C147",
        "title": "Biomedical Imaging",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "155",
        "title": "Mathematical Imaging",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "164",
        "title": "Optimization",
        "chem_14c": False,
    },
    {
        "subject": "STATS", "number": "101A",
        "title": "Introduction to Data Analysis and Regression",
        "chem_14c": False,
    },
    {
        "subject": "STATS", "number": "101C",
        "title": "Statistical Models and Data Mining",
        "chem_14c": False,
    },
]

# ── Dynamical Modeling Track ──────────────────────────────────────────────────
# Pick 3 from list (at most 2 from MATH), plus 2 Life Science electives.

DYNAMICAL_MODELING_TRACK = [
    {
        "subject": "C&S BIO", "number": "M186",
        "title": "Mathematical Biology",
        "note": "Or COM SCI M182",
        "chem_14c": False,
    },
    {
        "subject": "EC ENGR", "number": "102",
        "title": "Systems and Signals",
        "chem_14c": False,
    },
    {
        "subject": "EC ENGR", "number": "113",
        "title": "Digital Control Systems",
        "chem_14c": False,
    },
    {
        "subject": "EE BIOL", "number": "C119A",
        "title": "Mathematical and Computational Methods in Ecology",
        "chem_14c": False,
    },
    {
        "subject": "EE BIOL", "number": "C119B",
        "title": "Theoretical Ecology",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "134",
        "title": "Linear and Nonlinear Systems of Differential Equations",
        "note": "Or MATH 135",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "136",
        "title": "Partial Differential Equations",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "142",
        "title": "Mathematical Modeling",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "146",
        "title": "Methods of Applied Mathematics",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "168",
        "title": "Graph Theory",
        "chem_14c": False,
    },
    {
        "subject": "MATH", "number": "171",
        "title": "Stochastic Processes",
        "chem_14c": False,
    },
]

# ── Life Science Electives (choose any 2, can mix areas) ─────────────────────

LIFE_SCIENCE_COURSES = {
    "Biochemistry": [
        {
            "subject": "CHEM", "number": "153A",
            "title": "Biochemistry: Structure, Enzymes, and Metabolism",
            "chem_14c": True,   # CHEM 153A requires CHEM 14C as a direct prerequisite
        },
        {
            "subject": "CHEM", "number": "153B",
            "title": "Biochemistry: Regulation",
            "chem_14c": True,
        },
    ],
    "Ecology": [
        {"subject": "EE BIOL", "number": "100",  "title": "Introduction to Ecology and Behavior",      "chem_14c": False},
        {"subject": "EE BIOL", "number": "116",  "title": "Conservation Biology",                       "chem_14c": False},
        {"subject": "EE BIOL", "number": "120",  "title": "Population Genetics",                        "chem_14c": False},
        {"subject": "EE BIOL", "number": "129",  "title": "Biology of Marine Plants and Animals",       "chem_14c": False},
        {"subject": "EE BIOL", "number": "161",  "title": "Evolutionary Ecology",                       "chem_14c": False},
        {"subject": "EE BIOL", "number": "C172", "title": "Comparative Animal Physiology",              "chem_14c": False},
        {"subject": "EE BIOL", "number": "C174", "title": "Marine Ecology",                             "chem_14c": False},
    ],
    "Epidemiology": [
        {"subject": "EPIDEM", "number": "100",   "title": "Principles of Epidemiology",                 "chem_14c": False},
        {"subject": "MIMG",   "number": "101",   "title": "Microbiology",                               "chem_14c": False},
        {"subject": "MIMG",   "number": "102",   "title": "Medical Microbiology",                       "chem_14c": False},
        {"subject": "MIMG",   "number": "168",   "title": "Virology",                                   "chem_14c": False},
        {"subject": "MIMG",   "number": "C185A", "title": "Mechanisms of Pathogenesis",                 "chem_14c": False},
    ],
    "Genetics & Molecular Biology": [
        {"subject": "MCD BIO", "number": "100",  "title": "Genetics",                                   "chem_14c": False},
        {"subject": "LIFESCI", "number": "107",  "title": "Genetics and Society",                       "chem_14c": False},
        {"subject": "MCD BIO", "number": "138",  "title": "Stem Cell Biology",                          "chem_14c": False},
        {"subject": "MCD BIO", "number": "140",  "title": "Developmental Biology",                      "chem_14c": False},
        {"subject": "MCD BIO", "number": "144",  "title": "Cell Biology",                               "chem_14c": False},
        {"subject": "MCD BIO", "number": "165A", "title": "Molecular Biology",                          "chem_14c": False},
    ],
    "Neurosystems": [
        {"subject": "NEUROSC", "number": "M101A", "title": "Neuroscience: Cellular and Molecular",      "note": "Or PSYCH 115", "chem_14c": False},
        {"subject": "NEUROSC", "number": "M101B", "title": "Neuroscience: Systems",                     "chem_14c": False},
        {"subject": "NEUROSC", "number": "102",   "title": "Neuroscience: Organ Systems",               "chem_14c": False},
        {"subject": "NEURO",   "number": "205",   "title": "Advanced Neuroscience",                     "chem_14c": False},
        {"subject": "NEURO",   "number": "260",   "title": "Computational Neuroscience",                "chem_14c": False},
        {"subject": "PHYSCI",  "number": "C144",  "title": "Sensory Systems Physiology",                "chem_14c": False},
        {"subject": "PHYSICS", "number": "C186",  "title": "Physical Neuroscience",                     "chem_14c": False},
        {"subject": "PSYCH",   "number": "119M",  "title": "Memory",                                    "chem_14c": False},
    ],
    "Physiology": [
        {"subject": "BIOENGR", "number": "C102", "title": "Bioengineering Physiology",                  "chem_14c": False},
        {"subject": "BIOMATH", "number": "206",  "title": "Mathematical Biology",                       "chem_14c": False},
        {
            "subject": "EE BIOL", "number": "170",
            "title": "Marine Biology",
            "note": "Or PHYSCI 166",
            "chem_14c": False,
        },
        {"subject": "PHYSCI",  "number": "149",  "title": "Advanced Physiology",                       "chem_14c": False},
    ],
}

# ── Master category registry (used by bot.py) ────────────────────────────────

CASB_CATEGORIES = {
    "core": {
        "label": "📚 Methodology Core (7 required)",
        "short": "Core",
        "courses": METHODOLOGY_CORE,
        "description": "Required of ALL CaSB tracks",
    },
    "bioinformatics": {
        "label": "🧬 Bioinformatics Track",
        "short": "Bioinformatics",
        "courses": BIOINFORMATICS_TRACK,
        "description": "⚠️ ALL courses in this track require CHEM 14C",
    },
    "datascience": {
        "label": "📊 Biological Data Sciences Track",
        "short": "Data Sciences",
        "courses": BIOLOGICAL_DATA_SCIENCES_TRACK,
        "description": "Pick 3 (≤2 from MATH) + 2 Life Sci electives",
    },
    "dynamical": {
        "label": "📈 Dynamical Modeling Track",
        "short": "Dynamical Modeling",
        "courses": DYNAMICAL_MODELING_TRACK,
        "description": "Pick 3 (≤2 from MATH) + 2 Life Sci electives",
    },
    "lifesci": {
        "label": "🌿 Life Science Electives",
        "short": "Life Sci",
        "courses": [c for area_courses in LIFE_SCIENCE_COURSES.values() for c in area_courses],
        "description": "Choose any 2; can mix areas",
    },
}
