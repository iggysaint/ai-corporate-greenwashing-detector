"""Reports for Ghana Stock Exchange companies that Substantia offers ready to assess.

An entry is added only after the file has been downloaded by the hosted API and its text confirmed to name the
right company and year. Most come from the company's own site; a few are copies of the exchange's releases kept by
SIC Brokerage, a Ghana Stock Exchange broker. `publication_date` is left out when it isn't known. Newest first.

`scan_text` marks a scan: the file holds pictures of pages, and its text was read once by `scripts/read_scan.py` and kept
in `app/scans/`. Every figure quoted in its assessment is compared with the pages before it is added.
"""

from typing import Dict, List

KNOWN_PUBLIC_REPORTS: Dict[str, List[Dict[str, str]]] = {
    "ACCESS": [
        {
            "title": "Access Bank (Ghana) 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-103_ACCESS_BANK_PLC_ANNUAL_REPORT_AND_FINANCIAL_STATEMENTS_FOR_THE_YEAR_ENDED_DECEMBER_31,_2024(2).pdf",
            "format": "pdf",
            "scan_text": "access_2024.txt",
        },
    ],
    "ADB": [
        {
            "title": "Agricultural Development Bank 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://agricbank.com/storage/2025-ADB-Annual-Report_Audited.pdf",
            "format": "pdf",
        },
        {
            "title": "Agricultural Development Bank 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://agricbank.com/wp-content/uploads/2025/09/Web_2024-ADB-Annual-Report-compressed-2.pdf",
            "format": "pdf",
        },
    ],
    "AGA": [
        {
            "title": "AngloGold Ashanti 2024 Sustainability Report",
            "source_type": "sustainability_report",
            "reporting_period": "2024",
            "source_url": "https://reports.anglogoldashanti.com/24/wp-content/uploads/2025/03/AGA-SR24.pdf",
            "format": "pdf",
        },
    ],
    "ASG": [
        {
            "title": "Asante Gold Annual Information Form, year ended January 31, 2024",
            "source_type": "unknown",
            "reporting_period": "2024",
            "source_url": "https://minedocs.com/27/Asante-AIF-01312024.pdf",
            "format": "pdf",
        },
    ],
    "BOPP": [
        {
            "title": "Benso Oil Palm Plantation 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://boppplc.com/assets/AnnualState/BOPP%2024_Annual%20Report%20&%20Financial%20Statements.pdf",
            "format": "pdf",
        },
    ],
    "CAL": [
        {
            "title": "CalBank 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://calbank.net/wp-content/uploads/2026/02/CalBank-PLC-2025-Annual-Report-FINAL_WEB.pdf",
            "format": "pdf",
        },
        {
            "title": "CalBank 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://calbank.net/wp-content/uploads/2025/10/2024-Annual-Report-CalBank_compressed.pdf",
            "format": "pdf",
        },
    ],
    "CLYD": [
        {
            "title": "Clydestone 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://clydestone.com/files/reports/q0j0_Clydestone%20Annual%20Report%202024.pdf",
            "format": "pdf",
        },
    ],
    "CMLT": [
        {
            "title": "Camelot Ghana 2023 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2023",
            "source_url": "https://www.camelotprint.com/wp-content/uploads/2025/06/Annual-report-2023-soft-copy.pdf",
            "format": "pdf",
        },
    ],
    "DASPHARMA": [
        {
            "title": "Dannex Ayrton Starwin 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-364_DANNEX_AYRTON_STARWIN_PLC_ANNUAL_REPORT_AND_FINANCIAL_STATEMENTS_FOR_THE_YEAR_ENDED_DECEMBER_31,_2024._(2).pdf",
            "format": "pdf",
        },
        {
            "title": "Dannex Ayrton Starwin 2021 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2021",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/DASPHARMA_ANNUAL_REPORT_ANF_FINANCIAL_STATEMENT_FOR_THE_YEAR_ENDED_DECEMBER_312021.pdf",
            "format": "pdf",
        },
    ],
    "EGH": [
        {
            "title": "Ecobank Ghana 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://www.ecobank.com/upload/publication/20260527091734787QH3WH5P2EE/20260601103938537N.pdf",
            "format": "pdf",
        },
        {
            "title": "Ecobank Ghana 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.ecobank.com/upload/publication/20250418104405729YDH4XZBQGP/202506040151505879.pdf",
            "format": "pdf",
        },
        {
            "title": "Ecobank Ghana 2023 Sustainability Report",
            "source_type": "sustainability_report",
            "reporting_period": "2023",
            "source_url": "https://www.ecobank.com/upload/publication/202404020850504564ZJAYM4HWV/20240402085045497C.pdf",
            "format": "pdf",
        },
        {
            "title": "Ecobank Ghana 2021 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2021",
            "source_url": "https://ecobank.com/upload/publication/20220525102700640K3GUUBSVP7/202206011030029468.pdf",
            "format": "pdf",
        },
    ],
    "EGL": [
        {
            "title": "Enterprise Group 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://myenterprisegroup.io/wp-content/uploads/sites/2/2025/06/Enteprise-Group-PLC-2024-Annual-Report.pdf",
            "format": "pdf",
        },
    ],
    "ETI": [
        {
            "title": "Ecobank Group 2025 Sustainability Report",
            "source_type": "sustainability_report",
            "reporting_period": "2025",
            "source_url": "https://www.ecobank.com/upload/Ecobank_SR2_RAO.pdf",
            "format": "pdf",
        },
        {
            "title": "Ecobank Group 2023 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2023",
            "source_url": "https://ecobank.com/upload/publication/20240520041518794WRA2QCW9MM/20240530114004486M.pdf",
            "format": "pdf",
        },
    ],
    "FML": [
        {
            "title": "Fan Milk 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://fanmilk.danone.com/content/dam/corp/local/africa/ghana/shareholder_information/FanMilk%202024%20ANNUAL%20REPORT.pdf",
            "format": "pdf",
        },
    ],
    "GGBL": [
        {
            "title": "Guinness Ghana Breweries Annual Report, year ended June 30, 2025",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-375_GUINNESS_GHANA_BREWERIES_PLC_ANNUAL_REPORT_AND_FINANCIAL_STATEMENTS_FOR_THE_YEAR_ENDED_JUNE_30,_2025_(2).pdf",
            "format": "pdf",
        },
    ],
    "GOIL": [
        {
            "title": "GOIL 2024 Annual Report and Financial Statements",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-135_GOIL_PLC_ANNUAL_REPORT_AND_CONSOLIDATED_FINANCIAL_STATEMENTS__FOR_THE_YEAR_ENDED_DECEMBER_31,_2024(2).pdf",
            "format": "pdf",
        },
        {
            "title": "GOIL 2023 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2023",
            "source_url": "https://goil.com.gh/wp-content/uploads/2024/06/Goil-2023_Rport_Final.pdf",
            "format": "pdf",
        },
    ],
    "IIL": [
        {
            "title": "Intravenous Infusions 2023 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2023",
            "source_url": "https://iil.com.gh/documents/2024/06/Final-IIL-plc-2024-Report.pdf",
            "format": "pdf",
        },
    ],
    "MAC": [
        {
            "title": "Mega African Capital 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-340_MEGA_AFRICAN_CAPITAL_LIMITED_ANNUAL_REPORT_AND_FINANCIAL_STATEMENTS_2024_(2).pdf",
            "format": "pdf",
        },
    ],
    "MTNGH": [
        {
            "title": "Scancom PLC (MTN Ghana) 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "publication_date": "2025-03-01",
            "source_url": "https://mtn.com.gh/wp-content/uploads/2025/03/MTNGH-2024-Annual-Report-vf.pdf",
            "format": "pdf",
        },
        {
            "title": "Scancom PLC (MTN Ghana) 2023 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2023",
            "publication_date": "2024-03-01",
            "source_url": "https://mtn.com.gh/wp-content/uploads/2024/03/MTNGH-2023-Annual-Report-v.f.pdf",
            "format": "pdf",
        },
        {
            "title": "Scancom PLC (MTN Ghana) 2022 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2022",
            "publication_date": "2023-09-01",
            "source_url": "https://mtn.com.gh/wp-content/uploads/2023/09/MTNGH-2022-Annual-Report.pdf",
            "format": "pdf",
        },
    ],
    "PBC": [
        {
            "title": "Produce Buying Company 2022 Annual Financial Statements",
            "source_type": "annual_report",
            "reporting_period": "2022",
            "source_url": "https://www.pbcgh.com/downloads/PBC_AnnualReports/PBCLimited_AnnualReport2021-2022.pdf",
            "format": "pdf",
        },
    ],
    "RBGH": [
        {
            "title": "Republic Bank (Ghana) 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.republicghana.com/wp-content/uploads/2025/06/REPUBLIC-BANK-AR-2025A-final.pdf",
            "format": "pdf",
        },
    ],
    "SCB": [
        {
            "title": "Standard Chartered Bank Ghana 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://av.sc.com/gh/content/docs/gh-scb-annual-report-2025.pdf",
            "format": "pdf",
        },
        {
            "title": "Standard Chartered Bank Ghana 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://av.sc.com/gh/content/docs/gh-scb-ghana-annual-report-2024.pdf",
            "format": "pdf",
        },
        {
            "title": "Standard Chartered Bank Ghana 2019 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2019",
            "source_url": "https://av.sc.com/gh/content/docs/gh-scb-annual-report-2019.pdf",
            "format": "pdf",
        },
    ],
    "SIC": [
        {
            "title": "SIC Insurance 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sic-gh.com/downloads/2024_Annual_Report.pdf",
            "format": "pdf",
        },
        {
            "title": "SIC Insurance 2023 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2023",
            "source_url": "https://www.sic-gh.com/downloads/sic_24_agm.pdf",
            "format": "pdf",
        },
    ],
    "SOGEGH": [
        {
            "title": "Societe Generale Ghana 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://societegenerale.com.gh/fileadmin/user_upload/SG_Ghana/PDF/Annual_reports_in_low_definition/SGGH_Ghana_2025_Financials.Final_Annual_Report__uv_.pdf",
            "format": "pdf",
        },
        {
            "title": "Societe Generale Ghana 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://societegenerale.com.gh/fileadmin/user_upload/SG_Ghana/PDF/Annual_reports_in_low_definition/SG_Ghana_2024_Financials_FINAL.pdf",
            "format": "pdf",
        },
    ],
    "TLW": [
        {
            "title": "Tullow Oil 2024 Annual Report and Accounts",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.tullowoil.com/media/ib0plqd0/tullow-oil-plc-annual-report-and-accounts-2024.pdf",
            "format": "pdf",
        },
    ],
    "TOTAL": [
        {
            "title": "TotalEnergies Marketing Ghana 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-113_TOTALENERGIES_MARKETING_GHANA_PLC_ANNUAL_REPORT_AND_FINANCIAL_STATEMENTS_FOR_THE_YEAR_ENDED_DECEMBER_31_2025(2).pdf",
            "format": "pdf",
        },
        {
            "title": "TotalEnergies Marketing Ghana 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-104_TOTALENERGIES_MARKETING_GHANA_PLC_ANNUAL_REPORT_AND_FINANCIAL_STATEMENTS_FOR_THE_YEAR_ENDED_DECEMBER_31,_2024_(2).pdf",
            "format": "pdf",
        },
    ],
    "CPC": [
        {
            # One report for two years: the year ended September 2022 and the one before
            "title": "Cocoa Processing Company 2021 and 2022 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2022",
            "source_url": "https://agm.goldentreeghana.com/downloads/CPC-Annual-Report-2022.pdf",
            "format": "pdf",
        },
    ],
    "UNIL": [
        {
            "title": "Unilever Ghana 2025 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2025",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-106_UNILEVER_GHANA_PLC_REPORT_AND_FINANCIAL_STATEMENTS_DECEMBER_31,_2025(2).pdf",
            "format": "pdf",
            "scan_text": "unil_2025.txt",
        },
        {
            "title": "Unilever Ghana 2024 Annual Report",
            "source_type": "annual_report",
            "reporting_period": "2024",
            "source_url": "https://www.sicbrokerage.com/files/press_releases/PR-098_UNILEVER_GHANA_PLC_REPORT_AND_FINANCIAL_STATEMENTS_DECEMBER_31,_2024_(2).pdf",
            "format": "pdf",
            "scan_text": "unil_2024.txt",
        },
    ],
}
