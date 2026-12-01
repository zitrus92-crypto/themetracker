# encoding: utf-8
"""
Thematic ETF Universe — shared across scraper and frontend.

QUELLE fuer themetracker UND trading-desk: nur hier bearbeiten.
trading-desk holt diese Datei vor jedem daily.yml-Lauf per raw.githubusercontent.
Priority 1 = core signal ETFs (used for theme aggregation)
Priority 2/3 = supplementary (shown in detail view)
"""

THEMATIC_ETFS = [
    # ── AI & TECH ──────────────────────────────────────────────
    {"ticker": "AIQ",  "name": "Global X AI & Technology",               "theme": "AI & Tech",        "priority": 1},
    {"ticker": "BOTZ", "name": "Global X Robotics & AI",                 "theme": "AI & Tech",        "priority": 1},
    {"ticker": "ROBO", "name": "ROBO Global Robotics & Automation",      "theme": "AI & Tech",        "priority": 1},
    {"ticker": "BAI",  "name": "iShares A.I. Innovation & Tech Active",  "theme": "AI & Tech",        "priority": 2},
    {"ticker": "ARTY", "name": "iShares Future AI & Tech Active",        "theme": "AI & Tech",        "priority": 2},
    {"ticker": "IVES", "name": "Dan Ives Wedbush AI Revolution",         "theme": "AI & Tech",        "priority": 2},
    {"ticker": "CHAT", "name": "Roundhill Generative AI & Tech",         "theme": "AI & Tech",        "priority": 2},
    {"ticker": "HUMN", "name": "Tema Humanoid Robotics & AI",            "theme": "AI & Tech",        "priority": 2},
    {"ticker": "THNQ", "name": "ROBO Global Artificial Intelligence",    "theme": "AI & Tech",        "priority": 3},

    # ── SEMICONDUCTORS ─────────────────────────────────────────
    {"ticker": "SMH",  "name": "VanEck Semiconductor",                   "theme": "Semiconductors",   "priority": 1},
    {"ticker": "SOXX", "name": "iShares Semiconductor",                  "theme": "Semiconductors",   "priority": 1},
    {"ticker": "PSI",  "name": "Invesco Dynamic Semiconductors",         "theme": "Semiconductors",   "priority": 1},
    {"ticker": "FTXL", "name": "First Trust Nasdaq Semiconductor",       "theme": "Semiconductors",   "priority": 2},
    {"ticker": "SOXQ", "name": "Invesco PHLX Semiconductor",             "theme": "Semiconductors",   "priority": 2},

    # ── QUANTUM ────────────────────────────────────────────────
    {"ticker": "QTUM", "name": "Defiance Quantum",                       "theme": "Quantum",          "priority": 1},

    # ── CYBERSECURITY ──────────────────────────────────────────
    {"ticker": "CIBR", "name": "First Trust Nasdaq Cybersecurity",       "theme": "Cybersecurity",    "priority": 1},
    {"ticker": "HACK", "name": "ETFMG Prime Cyber Security",             "theme": "Cybersecurity",    "priority": 1},
    {"ticker": "BUG",  "name": "Global X Cybersecurity",                 "theme": "Cybersecurity",    "priority": 2},
    {"ticker": "IHAK", "name": "iShares Cybersecurity & Tech",           "theme": "Cybersecurity",    "priority": 2},

    # ── DIGITAL INFRASTRUCTURE ─────────────────────────────────
    {"ticker": "DTCR", "name": "Global X Data Center & Digital Infra",   "theme": "Digital Infra",    "priority": 1},

    # ── CLOUD & SAAS ───────────────────────────────────────────
    {"ticker": "CLOU", "name": "Global X Cloud Computing",               "theme": "Cloud & SaaS",     "priority": 1},
    {"ticker": "WCLD", "name": "WisdomTree Cloud Computing",             "theme": "Cloud & SaaS",     "priority": 1},
    {"ticker": "SKYY", "name": "First Trust Cloud Computing",            "theme": "Cloud & SaaS",     "priority": 1},

    # ── NUCLEAR ────────────────────────────────────────────────
    {"ticker": "NLR",  "name": "VanEck Uranium & Nuclear",               "theme": "Nuclear",          "priority": 1},
    {"ticker": "NUKZ", "name": "Range Nuclear Renaissance Index",         "theme": "Nuclear",          "priority": 1},
    {"ticker": "URA",  "name": "Global X Uranium",                       "theme": "Nuclear",          "priority": 1},
    {"ticker": "URNM", "name": "Sprott Uranium Miners",                  "theme": "Nuclear",          "priority": 2},

    # ── CLEAN ENERGY ───────────────────────────────────────────
    {"ticker": "ICLN", "name": "iShares Global Clean Energy",            "theme": "Clean Energy",     "priority": 1},
    {"ticker": "QCLN", "name": "First Trust Nasdaq Clean Edge Energy",   "theme": "Clean Energy",     "priority": 1},

    # ── INFRASTRUCTURE ─────────────────────────────────────────
    {"ticker": "PAVE", "name": "Global X U.S. Infrastructure Dev.",      "theme": "Infrastructure",   "priority": 1},
    {"ticker": "IFRA", "name": "iShares U.S. Infrastructure",            "theme": "Infrastructure",   "priority": 1},
    {"ticker": "GRID", "name": "First Trust Nasdaq Clean Edge Grid",     "theme": "Infrastructure",   "priority": 2},

    # ── DEFENSE ────────────────────────────────────────────────
    {"ticker": "SHLD", "name": "Global X Defense Tech",                  "theme": "Defense",          "priority": 1},
    {"ticker": "ITA",  "name": "iShares U.S. Aerospace & Defense",       "theme": "Defense",          "priority": 1},
    {"ticker": "XAR",  "name": "SPDR S&P Aerospace & Defense",           "theme": "Defense",          "priority": 1},

    # ── SPACE ──────────────────────────────────────────────────
    {"ticker": "UFO",  "name": "Procure Space",                          "theme": "Space",            "priority": 1},
    {"ticker": "ARKX", "name": "ARK Space Exploration & Innovation",     "theme": "Space",            "priority": 1},

    # ── BIOTECH & GENOMICS ─────────────────────────────────────
    {"ticker": "ARKG", "name": "ARK Genomic Revolution",                 "theme": "Biotech",          "priority": 1},
    {"ticker": "IBB",  "name": "iShares Biotechnology",                  "theme": "Biotech",          "priority": 1},
    {"ticker": "XBI",  "name": "SPDR S&P Biotech",                       "theme": "Biotech",          "priority": 1},
    {"ticker": "GNOM", "name": "Global X Genomics & Biotechnology",      "theme": "Biotech",          "priority": 2},
    {"ticker": "IDNA", "name": "iShares Genomics Immunology Healthcare", "theme": "Biotech",          "priority": 2},

    # ── EV & MOBILITY ──────────────────────────────────────────
    {"ticker": "IDRV", "name": "iShares Self-Driving EV & Tech",         "theme": "EV & Mobility",    "priority": 1},
    {"ticker": "LIT",  "name": "Global X Lithium & Battery Tech",        "theme": "EV & Mobility",    "priority": 1},

    # ── FINTECH & BLOCKCHAIN ───────────────────────────────────
    {"ticker": "FINX", "name": "Global X FinTech",                       "theme": "Fintech",          "priority": 1},
    {"ticker": "ARKF", "name": "ARK Fintech Innovation",                 "theme": "Fintech",          "priority": 1},
    {"ticker": "BLOK", "name": "Amplify Transformational Data Sharing",  "theme": "Fintech",          "priority": 2},
    {"ticker": "BKCH", "name": "Global X Blockchain",                    "theme": "Fintech",          "priority": 2},

    # ── MATERIALS & METALS ─────────────────────────────────────
    {"ticker": "REMX", "name": "VanEck Rare Earth & Strategic Metals",   "theme": "Materials",        "priority": 1},
    {"ticker": "COPX", "name": "Global X Copper Miners",                 "theme": "Materials",        "priority": 1},
    {"ticker": "GDX",  "name": "VanEck Gold Miners",                     "theme": "Materials",        "priority": 1},
    {"ticker": "GDXJ", "name": "VanEck Junior Gold Miners",              "theme": "Materials",        "priority": 1},
    {"ticker": "SIL",  "name": "Global X Silver Miners",                 "theme": "Materials",        "priority": 2},
    {"ticker": "SILJ", "name": "ETFMG Prime Junior Silver Miners",       "theme": "Materials",        "priority": 2},
    {"ticker": "PICK", "name": "iShares MSCI Global Metals & Mining",    "theme": "Materials",        "priority": 2},

    # ── MOMENTUM FACTOR ────────────────────────────────────────
    {"ticker": "MTUM", "name": "iShares MSCI USA Momentum Factor",       "theme": "Momentum",         "priority": 1},
    {"ticker": "FDMO", "name": "Fidelity Momentum Factor",               "theme": "Momentum",         "priority": 2},

    # ── CRYPTO ─────────────────────────────────────────────────
    {"ticker": "IBIT", "name": "iShares Bitcoin Trust",                  "theme": "Crypto",           "priority": 1},
    {"ticker": "GBTC", "name": "Grayscale Bitcoin Trust",                "theme": "Crypto",           "priority": 1},
    {"ticker": "ARKK", "name": "ARK Innovation",                         "theme": "Crypto",           "priority": 2},

    # ── OIL & GAS ──────────────────────────────────────────────
    {"ticker": "XLE",  "name": "Energy Select Sector SPDR",             "theme": "Oil & Gas",       "priority": 1},
    {"ticker": "XOP",  "name": "SPDR S&P Oil & Gas E&P",                "theme": "Oil & Gas",       "priority": 1},
    {"ticker": "OIH",  "name": "VanEck Oil Services",                   "theme": "Oil & Gas",       "priority": 2},

    # ── HOMEBUILDERS ───────────────────────────────────────────
    {"ticker": "ITB",  "name": "iShares U.S. Home Construction",        "theme": "Homebuilders",    "priority": 1},
    {"ticker": "XHB",  "name": "SPDR S&P Homebuilders",                 "theme": "Homebuilders",    "priority": 1},

    # ── REGIONAL BANKS ─────────────────────────────────────────
    {"ticker": "KRE",  "name": "SPDR S&P Regional Banking",             "theme": "Regional Banks",  "priority": 1},
    {"ticker": "KBE",  "name": "SPDR S&P Bank",                         "theme": "Regional Banks",  "priority": 2},

    # ── SOFTWARE ───────────────────────────────────────────────
    {"ticker": "IGV",  "name": "iShares Expanded Tech-Software",        "theme": "Software",        "priority": 1},

    # ── CHINA INTERNET ─────────────────────────────────────────
    {"ticker": "KWEB", "name": "KraneShares CSI China Internet",        "theme": "China Internet",  "priority": 1},

    # ── RETAIL ─────────────────────────────────────────────────
    {"ticker": "XRT",  "name": "SPDR S&P Retail",                       "theme": "Retail",          "priority": 1},

    # ── SOLAR ──────────────────────────────────────────────────
    {"ticker": "TAN",  "name": "Invesco Solar",                         "theme": "Solar",           "priority": 1},

    # ── AIRLINES ───────────────────────────────────────────────
    {"ticker": "JETS", "name": "U.S. Global Jets",                      "theme": "Airlines",        "priority": 1},

    # ── PRECIOUS METALS ────────────────────────────────────────
    {"ticker": "GLD",  "name": "SPDR Gold Shares",                      "theme": "Precious Metals", "priority": 1},
    {"ticker": "SLV",  "name": "iShares Silver Trust",                  "theme": "Precious Metals", "priority": 1},

    # ── UTILITIES ──────────────────────────────────────────────
    {"ticker": "XLU",  "name": "Utilities Select Sector SPDR",          "theme": "Utilities",       "priority": 1},

    # ── BITCOIN MINERS ─────────────────────────────────────────
    {"ticker": "WGMI", "name": "CoinShares Bitcoin Mining",             "theme": "Bitcoin Miners",  "priority": 1},

    # ── CANNABIS ───────────────────────────────────────────────
    {"ticker": "MSOS", "name": "AdvisorShares Pure US Cannabis",        "theme": "Cannabis",        "priority": 1},

    # ── MEDTECH ────────────────────────────────────────────────
    {"ticker": "IHI",  "name": "iShares U.S. Medical Devices",          "theme": "Medtech",         "priority": 1},

    # ── METALS & MINING ────────────────────────────────────────
    {"ticker": "XME",  "name": "SPDR S&P Metals & Mining",              "theme": "Metals & Mining",     "priority": 1},

    # ── TRANSPORTATION ─────────────────────────────────────────
    {"ticker": "IYT",  "name": "iShares U.S. Transportation",           "theme": "Transportation",      "priority": 1},

    # ── INSURANCE ──────────────────────────────────────────────
    {"ticker": "KIE",  "name": "SPDR S&P Insurance",                    "theme": "Insurance",           "priority": 1},

    # ── HEALTHCARE PROVIDERS ───────────────────────────────────
    {"ticker": "IHF",  "name": "iShares U.S. Healthcare Providers",     "theme": "Healthcare Providers", "priority": 1},

    # ── PHARMA ─────────────────────────────────────────────────
    {"ticker": "IHE",  "name": "iShares U.S. Pharmaceuticals",          "theme": "Pharma",              "priority": 1},
    {"ticker": "XPH",  "name": "SPDR S&P Pharmaceuticals",              "theme": "Pharma",              "priority": 2},

    # ── CAPITAL MARKETS ────────────────────────────────────────
    {"ticker": "IAI",  "name": "iShares U.S. Broker-Dealers & Exchanges", "theme": "Capital Markets",     "priority": 1},

    # ── INTERNET ───────────────────────────────────────────────
    {"ticker": "FDN",  "name": "First Trust Dow Jones Internet",        "theme": "Internet",            "priority": 1},

    # ── REITS ──────────────────────────────────────────────────
    {"ticker": "VNQ",  "name": "Vanguard Real Estate",                  "theme": "REITs",               "priority": 1},
    {"ticker": "REM",  "name": "iShares Mortgage Real Estate",          "theme": "REITs",               "priority": 2},

    # ── NATURAL GAS ────────────────────────────────────────────
    {"ticker": "UNG",  "name": "United States Natural Gas Fund",        "theme": "Natural Gas",         "priority": 1},
    {"ticker": "FCG",  "name": "First Trust Natural Gas",               "theme": "Natural Gas",         "priority": 1},

    # ── CRUDE OIL ──────────────────────────────────────────────
    {"ticker": "USO",  "name": "United States Oil Fund",                "theme": "Crude Oil",           "priority": 1},

    # ── AGRICULTURE ────────────────────────────────────────────
    {"ticker": "MOO",  "name": "VanEck Agribusiness",                   "theme": "Agriculture",         "priority": 1},
    {"ticker": "DBA",  "name": "Invesco DB Agriculture",                "theme": "Agriculture",         "priority": 1},
]

# Quick lookups
ETF_BY_TICKER = {e["ticker"]: e for e in THEMATIC_ETFS}
ALL_TICKERS   = [e["ticker"] for e in THEMATIC_ETFS]
P1_TICKERS    = [e["ticker"] for e in THEMATIC_ETFS if e["priority"] == 1]
ALL_THEMES    = list(dict.fromkeys(e["theme"] for e in THEMATIC_ETFS))  # order-preserving unique
