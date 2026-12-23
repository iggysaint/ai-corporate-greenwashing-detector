"""Saved list of Ghana Stock Exchange companies.

The live list comes from a free community service that can be slow, offline or closed to cloud servers. This copy
keeps the site usable then, and supplies full names, because the live list only returns symbols. Symbols were
checked against public GSE listings in December 2026. It holds names and sectors only: no prices or other figures.
"""

from typing import Dict, Tuple

SAVED_COMPANIES: Dict[str, Tuple[str, str]] = {
    "ACCESS": ("Access Bank (Ghana) PLC", "Banking"),
    "ADB": ("Agricultural Development Bank PLC", "Banking"),
    "AGA": ("AngloGold Ashanti plc", "Mining"),
    "ALW": ("Aluworks PLC", "Manufacturing"),
    "ASG": ("Asante Gold Corporation", "Mining"),
    "BOPP": ("Benso Oil Palm Plantation PLC", "Agriculture"),
    "CAL": ("CalBank PLC", "Banking"),
    "CLYD": ("Clydestone (Ghana) PLC", "Technology"),
    "CMLT": ("Camelot Ghana PLC", "Manufacturing"),
    "CPC": ("Cocoa Processing Company PLC", "Food processing"),
    "DASPHARMA": ("Dannex Ayrton Starwin PLC", "Pharmaceuticals"),
    "EGH": ("Ecobank Ghana PLC", "Banking"),
    "EGL": ("Enterprise Group PLC", "Insurance"),
    "ETI": ("Ecobank Transnational Incorporated", "Banking"),
    "FML": ("Fan Milk PLC", "Food and beverages"),
    "GCB": ("GCB Bank PLC", "Banking"),
    "GGBL": ("Guinness Ghana Breweries PLC", "Beverages"),
    "GOIL": ("GOIL PLC", "Oil and gas"),
    "IIL": ("Intravenous Infusions PLC", "Pharmaceuticals"),
    "MAC": ("Mega African Capital PLC", "Financial services"),
    "MTNGH": ("Scancom PLC (MTN Ghana)", "Telecommunications"),
    "PBC": ("Produce Buying Company PLC", "Agriculture"),
    "RBGH": ("Republic Bank (Ghana) PLC", "Banking"),
    "SCB": ("Standard Chartered Bank Ghana PLC", "Banking"),
    "SIC": ("SIC Insurance PLC", "Insurance"),
    "SOGEGH": ("Societe Generale Ghana PLC", "Banking"),
    "TLW": ("Tullow Oil plc", "Oil and gas"),
    "TOTAL": ("TotalEnergies Marketing Ghana PLC", "Oil and gas"),
    "UNIL": ("Unilever Ghana PLC", "Consumer goods"),
}
