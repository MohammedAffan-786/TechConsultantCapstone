from __future__ import annotations

SAMPLE_TRANSCRIPTS: list[dict[str, str]] = [
    {
        "id": "meeting_1_kickoff",
        "title": "Meeting 1: BrightSmile Dental Directory — Discovery Call",
        "client_name": "BrightSmile Dental Network",
        "project_title": "BrightSmile Dental Directory Launch",
        "transcript": (
            "Consultant: Thanks for joining, Sarah! Tell me what you want to launch in phase one.\n"
            "Client (Sarah): We're launching a directory of 500 dental clinics across Texas. "
            "First, we need Stripe recurring billing so clinics can pay $49/month.\n"
            "Second, we have all 500 clinics in an Excel spreadsheet and want to bulk CSV import them.\n"
            "Third, we want our Instagram and LinkedIn social media links in the footer.\n"
            "Fourth, make the search bar smarter—patients should filter by emergency dental care and zip code."
        ),
    },
    {
        "id": "meeting_2_followup_changes",
        "title": "Meeting 2: BrightSmile Follow-Up — Scope Changes & Extra Requests",
        "client_name": "BrightSmile Dental Network",
        "project_title": "BrightSmile Dental Directory — Follow-Up Change Order",
        "transcript": (
            "Consultant: Welcome back Sarah! Let's review any updates since our kickoff call.\n"
            "Client (Sarah): Good news and a few changes. Keep Stripe recurring billing and the footer social media links, "
            "and keep the smart search filter.\n"
            "Change 1: Instead of a one-time CSV import, we now want an automated two-way HubSpot CRM sync so clinic records update live.\n"
            "New item 2: We also need a bilingual English and Spanish toggle for Texas patients.\n"
            "New item 3: Our board also asked if you can build a native iOS and Android mobile app for patients to book appointments."
        ),
    },
    {
        "id": "meeting_3_b2b_marketplace",
        "title": "Meeting 3: Apex Industrial Parts — B2B Supplier Portal",
        "client_name": "Apex Industrial Supply",
        "project_title": "Apex B2B Supplier & RFQ Marketplace",
        "transcript": (
            "Consultant: Hi Marcus, walk us through what Apex Industrial needs.\n"
            "Client (Marcus): We connect 300 machine-part suppliers with factory buyers. "
            "We need buyers to filter suppliers by ISO certification and submit an RFQ to multiple vendors at once.\n"
            "We also want to send a monthly mass email newsletter to all active suppliers, and connect Stripe for annual vendor dues."
        ),
    },
]
