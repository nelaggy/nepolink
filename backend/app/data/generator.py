"""Deterministic seeded synthetic world generator for NepoLink."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import random
from typing import NamedTuple

from app.config import SEED
from app.models.domain import (
    Company,
    FamilyStatus,
    FamilySubtype,
    Job,
    Message,
    Post,
    SocialEdge,
    User,
    WorldData,
)
from app.models.honeypot import ExecutiveSignals, OperativeProfile

REFERENCE_TIME = datetime(2026, 10, 15, 12, 0, 0, tzinfo=timezone.utc)


class _EmployeeSpec(NamedTuple):
    id: str
    name: str
    title: str
    level: int
    department: str
    team: str
    manager_id: str | None


class _JobSpec(NamedTuple):
    title: str
    company_id: str
    hiring_manager_id: str
    level: int
    department: str
    team: str
    description: str


# ---------------------------------------------------------------------------
# Message register banks (for varied sentiment, formality & bad-texter signal)
# ---------------------------------------------------------------------------

WARM_FAMILY_BANTER: list[str] = [
    "Hey! Are you coming to Sunday dinner? Mom made way too much pasta again lol",
    "Just saw your update, so proud of you!! Let's grab coffee this week",
    "Uncle Rich said you're looking around right now — seriously ping me anytime",
    "Can you believe Dad tried to explain Kubernetes at Thanksgiving haha",
    "Sending you that deck tonight! Also happy early birthday!!",
    "Wait that's amazing news, let's celebrate Friday after work",
    "Always got your back. Text me when you're free to catch up",
    "Just landed back in SF — brunch this weekend?",
    "Haha love that for you. Keep me posted on how the chat goes!",
    "You crushed it. Seriously don't stress, we'll figure it out together",
    "Family group chat is unhinged today, thought you'd appreciate a breather",
    "Dropped your name at lunch today, everyone's already excited to meet you",
]

WARM_FRIEND_BANTER: list[str] = [
    "No way, I was literally just thinking about our road trip! How have you been?",
    "Let's catch up soon!! Feels like forever since we got ramen",
    "Haha classic. Honestly miss having you around the office",
    "Just sent over the notes — hope they help with your prep!",
    "Wait are you going to the mixer on Thursday? Would love to see you",
    "Thank you!! You saved me on that last-minute review",
    "Still laughing about that panel Q&A. Drinks next week?",
    "Happy to introduce you anytime, just say the word!",
    "Good luck tomorrow, you're going to nail it!",
    "Yeah totally down for Friday! What time works?",
]

PRIYA_MARCH_THREAD: list[tuple[bool, str, int]] = [
    # (chloe_sends, content, days_before_ref) -> ends in March 2026 (>= 210 days silent)
    (True, "Priya!! Saw Meridian AI's new release, congrats to your team!", 258),
    (False, "Thanks Chloe!! It's been nonstop over here, how are you?", 257),
    (True, "Surviving! We definitely need to grab matcha and catch up soon", 240),
    (False, "Yes 100%! March is crazy with evals but let's do early April!", 221),
    (True, "Sounds good! Ping me whenever April opens up for you", 215),  # 2026-03-14
]

DRY_BAD_TEXTER_REPLIES: list[str] = [
    "Acknowledged. Will review Thursday.",
    "Received. Thank you for the update.",
    "Understood. Let us reconvene next week.",
    "Noted. Please send the revised numbers prior to 3pm.",
    "Confirmed. See you on the 2pm sync.",
    "Appreciate the work on the Q3 board deck.",
    "Fine by me. Proceed as discussed.",
    "Reviewed. Looks solid. Keep me posted.",
    "On my calendar. Will follow up Monday.",
    "Good catch. Let's align before the board call.",
]

DRY_WARM_INNER_CIRCLE: list[str] = [
    "Appreciate you stepping in on the Q3 deck. Saved the afternoon.",
    "Good work today. Let's grab a quick coffee before the Thursday review.",
    "Count on my support for the headcount ask. Keep it quiet for now.",
    "Helpful context. Happy to back your proposal with the CEO.",
    "Trusted read on the situation. Thanks for flagging early.",
]

CORPORATE_NORMAL: list[str] = [
    "Hey, do you have 15 minutes tomorrow to sync on the Q4 roadmap?",
    "Just shared the hiring plan doc — let me know if the leveling looks right.",
    "Thanks for looping me in on the partner call, went smoothly.",
    "Quick question on the vendor timeline before Friday's standup.",
    "Great running into you at the all-hands! Let's follow up on the API spec.",
    "Could you take a quick look at the PR when you get a minute?",
    "Following up on our chat about cross-team dependencies.",
    "Appreciate the intro — we've got a call scheduled for Tuesday.",
    "Let me know if you need another reviewer on the architecture memo.",
    "Sounds like a plan. I'll send the calendar invite shortly.",
]

COLD_OUTREACH_MESSAGES: list[str] = [
    "Dear Sir/Madam, I hope this message finds you well. I would welcome an informational interview.",
    "Following up politely on my previous correspondence regarding potential synergies.",
    "Circling back once more to respectfully request 15 minutes on your calendar.",
    "I noticed your impressive leadership trajectory and wanted to connect professionally.",
]

COLD_BRUSH_OFFS: list[str] = [
    "Please submit your application through our careers portal.",
    "I am unable to take informational calls at this time.",
]

FAMILY_POSTS: list[str] = [
    "Proud to announce our Core Payments team at Stripe just hit 99.999% uptime across peak volume. Hiring sharp builders who care about craft!",
    "New Stripe Checkout redesign is live! Huge shoutout to our Design Systems crew for obsessing over every millisecond.",
    "Sunday rule: zero laptops, maximum espresso, and letting the next generation argue about AI valuations.",
    "Reflecting on twenty years of mentoring young engineers — character and curiosity still beat everything else on paper.",
    "Hosting our Q4 Founder Network roundtable at Loomis Capital next week. Always energized by operators who build through noise.",
]

CONNECTION_POSTS: list[str] = [
    "Incredible progress from the Alignment & Eval team at Meridian AI this quarter. Benchmark transparency matters.",
    "Nothing beats shipping clean merchant workflows with people you actually trust.",
    "Unpopular opinion: half of product strategy is just knowing which meetings to cancel.",
    "Big week wrapping up Q3 board prep — grateful for colleagues who keep a cool head under pressure.",
    "Reminder that warm introductions exist for a reason: people want to work with folks they already vouch for.",
    "Finally taking a breather after two back-to-back launches. Coffee chats open next week!",
    "Always happy to chat with smart operators exploring their next move in fintech or SaaS.",
]

STRANGER_THOUGHT_LEADERSHIP: list[str] = [
    "I woke up at 4:15am, took an ice bath, and realized B2B SaaS churn is a mindset problem. Agree?",
    "I fired my best friend at 6am. Here are 9 lessons on radical accountability.",
    "Hot take: resumes are dead. I only hire people who can explain enterprise margins in 14 words.",
    "My 6-year-old asked me about discounted cash flows over Cheerios. That's when I knew we'd beat Q4.",
    "Stop networking. Start building authentic value ecosystems. Thoughts?",
    "Left a 7-figure offer on the table to chase a steeper learning curve. Best decision I ever made.",
    "If your calendar isn't color-coded by strategic leverage, you're already behind.",
    "Watched a barista optimize espresso throughput and immediately rewrote our entire GTM playbook.",
    "Everyone wants to be a thought leader until it's time to post at 5:30am on a Sunday.",
    "Three things I never compromise on: hydration, pipeline velocity, and quiet confidence.",
    "People ask how I read 100 books a year. Simple: I only read the table of contents and extrapolate.",
    "Rejected from 14 internships. Now I run a team of 40. Never underestimate grit.",
    "Unpopular opinion: synergy isn't a buzzword if you actually synergize.",
    "Just wrapped 6 hours of deep work in an airport lounge. Environment is a choice.",
    "Hiring isn't about pedigree. It's about finding missionaries who love spreadsheets.",
    "Every 'no' is just a 'not yet' wearing a poorly tailored suit.",
    "Culture eats strategy for breakfast, and operational rigor eats culture for lunch.",
    "Spent the weekend offline in Big Sur rethinking multi-cloud unit economics.",
    "If you're the smartest person in the Zoom room, check if you forgot to admit the waiting room.",
    "Just declined three podcasts to focus on shipping. Silence is the ultimate flex.",
    "Your network isn't your net worth — your responsiveness on Slack is.",
    "Grateful to announce I've been humbled by a promotion I thoroughly campaigned for.",
    "Ten years ago I had zero connections. Today I have 500+ and a podcast.",
    "Disrupting disruption itself. More to share Tuesday.",
]


def _build_companies() -> list[Company]:
    return [
        Company(id="comp_stripe", name="Stripe", industry="FinTech"),
        Company(id="comp_apex", name="Apex Cloud", industry="Enterprise SaaS"),
        Company(id="comp_meridian", name="Meridian AI", industry="AI Infrastructure"),
        Company(id="comp_vanguard", name="Vanguard Bio", industry="Biotech"),
        Company(id="comp_loomis", name="Loomis Capital", industry="Venture Capital"),
    ]


def _build_employee_specs() -> dict[str, list[_EmployeeSpec]]:
    return {
        "comp_stripe": [
            _EmployeeSpec("usr_stripe_ceo", "Claire Lin", "Chief Executive Officer", 6, "Executive", "Executive", None),
            _EmployeeSpec("usr_richard_vance", "Richard Vance", "VP Engineering", 5, "Engineering", "Core Payments", "usr_stripe_ceo"),
            _EmployeeSpec("usr_stripe_vp_prod", "Hannah Brooks", "VP Product & Design", 5, "Product", "Product Strategy", "usr_stripe_ceo"),
            _EmployeeSpec("usr_stripe_dir_eng", "Devon Patel", "Director of Engineering", 4, "Engineering", "Core Payments", "usr_richard_vance"),
            _EmployeeSpec("usr_stripe_dir_des", "Nadia Kim", "Director of Design", 4, "Design", "Checkout Experience", "usr_stripe_vp_prod"),
            _EmployeeSpec("usr_stripe_dir_fin", "Owen Gallagher", "Director of Finance", 4, "Finance", "Treasury", "usr_stripe_ceo"),
            _EmployeeSpec("usr_tessa_vance", "Tessa Vance", "Staff Designer", 3, "Design", "Checkout Experience", "usr_stripe_dir_des"),
            _EmployeeSpec("usr_stripe_em", "Liam O'Connor", "Engineering Manager", 3, "Engineering", "Core Payments", "usr_stripe_dir_eng"),
            _EmployeeSpec("usr_sofia_alvarez", "Sofia Alvarez", "Product Manager", 3, "Product", "Merchant Growth", "usr_stripe_vp_prod"),
            _EmployeeSpec("usr_stripe_sr_eng", "Ethan Park", "Senior Software Engineer", 2, "Engineering", "Core Payments", "usr_stripe_em"),
            _EmployeeSpec("usr_stripe_sr_des", "Maya Lin", "Senior Product Designer", 2, "Design", "Checkout Experience", "usr_stripe_dir_des"),
            _EmployeeSpec("usr_stripe_sr_fin", "Noah Bennett", "Senior Financial Analyst", 2, "Finance", "Treasury", "usr_stripe_dir_fin"),
            _EmployeeSpec("usr_stripe_ic1_eng", "Zoe Chen", "Software Engineer I", 1, "Engineering", "Core Payments", "usr_stripe_em"),
            _EmployeeSpec("usr_stripe_ic1_ops", "Caleb Foster", "Operations Associate", 1, "Operations", "Risk Ops", "usr_stripe_dir_fin"),
        ],
        "comp_apex": [
            _EmployeeSpec("usr_apex_ceo", "Victor Sterling", "Chief Executive Officer", 6, "Executive", "Executive", None),
            _EmployeeSpec("usr_dave_miller", "Dave Miller", "VP Finance", 5, "Finance", "FP&A", "usr_apex_ceo"),
            _EmployeeSpec("usr_apex_vp_eng", "Rachel Cho", "VP Cloud Engineering", 5, "Engineering", "Platform", "usr_apex_ceo"),
            _EmployeeSpec("usr_apex_dir_sales", "Julian Mercer", "Director of Enterprise Sales", 4, "Sales", "Enterprise", "usr_apex_ceo"),
            _EmployeeSpec("usr_apex_dir_eng", "Simone Laurent", "Director of Platform", 4, "Engineering", "Platform", "usr_apex_vp_eng"),
            _EmployeeSpec("usr_apex_dir_fin", "Gavin Price", "Director of Corporate Finance", 4, "Finance", "FP&A", "usr_dave_miller"),
            _EmployeeSpec("usr_apex_mgr_fin", "Toby Henderson", "Finance Manager", 3, "Finance", "FP&A", "usr_apex_dir_fin"),
            _EmployeeSpec("usr_apex_em", "Aria Kapoor", "Engineering Manager", 3, "Engineering", "Platform", "usr_apex_dir_eng"),
            _EmployeeSpec("usr_apex_mgr_sales", "Lucas Silva", "Enterprise Sales Manager", 3, "Sales", "Enterprise", "usr_apex_dir_sales"),
            _EmployeeSpec("usr_apex_sr_eng", "Mina Takahashi", "Senior Cloud Engineer", 2, "Engineering", "Platform", "usr_apex_em"),
            _EmployeeSpec("usr_apex_sr_fin", "Derek Shaw", "Senior FP&A Analyst", 2, "Finance", "FP&A", "usr_apex_mgr_fin"),
            _EmployeeSpec("usr_apex_sr_sales", "Ivy Morales", "Senior Account Executive", 2, "Sales", "Enterprise", "usr_apex_mgr_sales"),
            _EmployeeSpec("usr_apex_ic1_eng", "Samir Rao", "Cloud Engineer I", 1, "Engineering", "Platform", "usr_apex_em"),
            _EmployeeSpec("usr_apex_ic1_sales", "Hailey Novak", "Sales Development Rep", 1, "Sales", "Enterprise", "usr_apex_mgr_sales"),
        ],
        "comp_meridian": [
            _EmployeeSpec("usr_meridian_ceo", "Jenson Hwang", "Co-Founder & CEO", 6, "Executive", "Executive", None),
            _EmployeeSpec("usr_meridian_vp_res", "Kieran Walsh", "VP Research", 5, "Research", "Foundation Models", "usr_meridian_ceo"),
            _EmployeeSpec("usr_meridian_vp_inf", "Camille Laurent", "VP Infrastructure", 5, "Engineering", "Training Infra", "usr_meridian_ceo"),
            _EmployeeSpec("usr_priya_nair", "Priya Nair", "Director of Applied AI", 4, "Research", "Alignment & Eval", "usr_meridian_vp_res"),
            _EmployeeSpec("usr_meridian_dir_inf", "Benji Sato", "Director of Compute Systems", 4, "Engineering", "Training Infra", "usr_meridian_vp_inf"),
            _EmployeeSpec("usr_meridian_em", "Farah Haddad", "ML Systems Manager", 3, "Engineering", "Training Infra", "usr_meridian_dir_inf"),
            _EmployeeSpec("usr_meridian_rm", "Jonas Lindqvist", "Research Manager", 3, "Research", "Foundation Models", "usr_meridian_vp_res"),
            _EmployeeSpec("usr_meridian_pm", "Clara Rossi", "Product Manager", 3, "Product", "Developer API", "usr_meridian_vp_inf"),
            _EmployeeSpec("usr_meridian_sr_ml", "Tariq Hassan", "Senior ML Engineer", 2, "Engineering", "Training Infra", "usr_meridian_em"),
            _EmployeeSpec("usr_meridian_sr_res", "Grace Wu", "Senior Research Scientist", 2, "Research", "Foundation Models", "usr_meridian_rm"),
            _EmployeeSpec("usr_meridian_sr_api", "Leo Fernandez", "Senior API Engineer", 2, "Product", "Developer API", "usr_meridian_pm"),
            _EmployeeSpec("usr_meridian_ic1_res", "Nora Jensen", "Research Associate", 1, "Research", "Alignment & Eval", "usr_priya_nair"),
            _EmployeeSpec("usr_meridian_ic1_inf", "Aiden Cruz", "Infrastructure Engineer I", 1, "Engineering", "Training Infra", "usr_meridian_em"),
        ],
        "comp_vanguard": [
            _EmployeeSpec("usr_vanguard_ceo", "Evelyn Cross", "Chief Executive Officer", 6, "Executive", "Executive", None),
            _EmployeeSpec("usr_vanguard_vp_clin", "Henrik Solberg", "VP Clinical Trials", 5, "Clinical", "Phase II Ops", "usr_vanguard_ceo"),
            _EmployeeSpec("usr_vanguard_vp_rd", "Miriam Goldstein", "VP Computational Biology", 5, "R&D", "Genomics", "usr_vanguard_ceo"),
            _EmployeeSpec("usr_vanguard_dir_rd", "Kenji Watanabe", "Director of Protein Engineering", 4, "R&D", "Genomics", "usr_vanguard_vp_rd"),
            _EmployeeSpec("usr_vanguard_dir_reg", "Claire Beaumont", "Director of Regulatory Affairs", 4, "Clinical", "Compliance", "usr_vanguard_vp_clin"),
            _EmployeeSpec("usr_vanguard_mgr_lab", "Soren Lindholm", "Lab Operations Manager", 3, "R&D", "Genomics", "usr_vanguard_dir_rd"),
            _EmployeeSpec("usr_vanguard_mgr_clin", "Paloma Vega", "Clinical Program Manager", 3, "Clinical", "Phase II Ops", "usr_vanguard_vp_clin"),
            _EmployeeSpec("usr_vanguard_mgr_bio", "Grant Holloway", "Bioinformatics Lead", 3, "R&D", "Assay Pipeline", "usr_vanguard_vp_rd"),
            _EmployeeSpec("usr_vanguard_sr_stat", "Ananya Bose", "Senior Biostatistician", 2, "Clinical", "Phase II Ops", "usr_vanguard_mgr_clin"),
            _EmployeeSpec("usr_vanguard_sr_sci", "Felix Hartmann", "Senior Assay Scientist", 2, "R&D", "Genomics", "usr_vanguard_mgr_lab"),
            _EmployeeSpec("usr_vanguard_sr_data", "Iris Park", "Senior Data Engineer", 2, "R&D", "Assay Pipeline", "usr_vanguard_mgr_bio"),
            _EmployeeSpec("usr_vanguard_ic1_clin", "Omar Farooq", "Clinical Research Associate", 1, "Clinical", "Phase II Ops", "usr_vanguard_mgr_clin"),
            _EmployeeSpec("usr_vanguard_ic1_bio", "Tess Whitaker", "Bioinformatics Analyst I", 1, "R&D", "Assay Pipeline", "usr_vanguard_mgr_bio"),
        ],
        "comp_loomis": [
            _EmployeeSpec("usr_loomis_ceo", "Jonathan Loomis", "Chief Executive Officer", 6, "Executive", "Investment Committee", None),
            _EmployeeSpec("usr_loomis_vp_port", "Victoria Kensington", "VP Portfolio Strategy", 5, "Portfolio", "Growth Equity", "usr_loomis_ceo"),
            _EmployeeSpec("usr_loomis_vp_cap", "Malcolm Reed", "VP Capital Markets", 5, "Investments", "Late Stage", "usr_loomis_ceo"),
            _EmployeeSpec("usr_diana_vance", "Diana Vance", "Director of Venture Ops", 4, "Portfolio", "Founder Network", "usr_loomis_vp_port"),
            _EmployeeSpec("usr_loomis_prin", "Rajesh Kulkarni", "Principal, Enterprise Tech", 4, "Investments", "Early Stage", "usr_loomis_vp_cap"),
            _EmployeeSpec("usr_loomis_mgr_plat", "Phoebe Hart", "Platform Manager", 3, "Portfolio", "Founder Network", "usr_diana_vance"),
            _EmployeeSpec("usr_loomis_mgr_inv", "Connor Walsh", "Senior Investment Associate", 3, "Investments", "Late Stage", "usr_loomis_vp_cap"),
            _EmployeeSpec("usr_loomis_mgr_ir", "Sienna Hayes", "IR Manager", 3, "Operations", "Investor Relations", "usr_loomis_vp_port"),
            _EmployeeSpec("usr_loomis_sr_inv", "Mateo Morales", "Senior Venture Associate", 2, "Investments", "Early Stage", "usr_loomis_prin"),
            _EmployeeSpec("usr_loomis_sr_port", "Jade Thompson", "Senior Portfolio Analyst", 2, "Portfolio", "Growth Equity", "usr_loomis_mgr_plat"),
            _EmployeeSpec("usr_loomis_sr_ops", "Ian Gallagher", "Senior Fund Accountant", 2, "Operations", "Investor Relations", "usr_loomis_mgr_ir"),
            _EmployeeSpec("usr_loomis_ic1_inv", "Kylie Dawson", "Investment Analyst", 1, "Investments", "Early Stage", "usr_loomis_prin"),
            _EmployeeSpec("usr_loomis_ic1_ops", "Trevor Ng", "Operations Analyst", 1, "Operations", "Investor Relations", "usr_loomis_mgr_ir"),
        ],
    }


def _build_users(rng: random.Random) -> list[User]:
    users: list[User] = []
    specs_by_company = _build_employee_specs()

    for company_id, specs in specs_by_company.items():
        for spec in specs:
            exec_signals: ExecutiveSignals | None = None
            if spec.id == "usr_dave_miller":
                exec_signals = ExecutiveSignals(
                    conferences_per_year=4,
                    nda_complaints=3,
                    insecure_messaging=True,
                )
            elif spec.level >= 3:
                confs = rng.randint(1, 5) if spec.level >= 4 else rng.randint(0, 2)
                ndas = rng.randint(0, 4) if spec.level >= 4 else rng.randint(0, 1)
                insec = rng.random() < (0.45 if spec.level >= 5 else 0.25)
                if spec.id == "usr_meridian_ceo":
                    exec_signals = ExecutiveSignals(
                        conferences_per_year=6,
                        nda_complaints=4,
                        insecure_messaging=True,
                    )
                else:
                    exec_signals = ExecutiveSignals(
                        conferences_per_year=confs,
                        nda_complaints=ndas,
                        insecure_messaging=insec,
                    )

            users.append(
                User(
                    id=spec.id,
                    name=spec.name,
                    title=spec.title,
                    company_id=company_id,
                    level=spec.level,
                    department=spec.department,
                    team=spec.team,
                    manager_id=spec.manager_id,
                    is_operative=False,
                    executive_signals=exec_signals,
                )
            )

    # Non-company users (Hero Chloe + family + Marcus Vance)
    users.extend(
        [
            User(
                id="usr_chloe_vance",
                name="Chloe Vance",
                title="Associate Product Strategist",
                company_id=None,
                level=None,
                department=None,
                team=None,
                manager_id=None,
                is_operative=False,
            ),
            User(
                id="usr_marcus_vance",
                name="Marcus Vance",
                title="Independent Growth Consultant",
                company_id=None,
                level=None,
                department=None,
                team=None,
                manager_id=None,
                is_operative=False,
            ),
            User(
                id="usr_arthur_vance",
                name="Arthur Vance",
                title="Retired Engineering Fellow",
                company_id=None,
                level=None,
                department=None,
                team=None,
                manager_id=None,
                is_operative=False,
            ),
            User(
                id="usr_catherine_vance",
                name="Catherine Vance",
                title="Principal Systems Architect",
                company_id=None,
                level=None,
                department=None,
                team=None,
                manager_id=None,
                is_operative=False,
            ),
        ]
    )

    # 8 Honeypot operatives
    operative_specs = [
        ("usr_elena_rostova", "Elena Rostova", "Fractional SaaS CFO", "Enterprise SaaS", 0.92, 0.91, True),
        ("usr_op_viktor", "Alicia Wong", "CEO, GigaSpeed Cloud (Singapore)", "AI Infrastructure", 0.95, 0.94, False),
        ("usr_op_nadia", "Nadia Volkov", "FinTech M&A Strategist", "FinTech", 0.88, 0.84, False),
        ("usr_op_julian", "Julian Moreau", "Stealth Venture Partner", "Venture Capital", 0.79, 0.87, False),
        ("usr_op_sloane", "Sloane Mercer", "Enterprise GTM Consultant", "Enterprise SaaS", 0.84, 0.78, False),
        ("usr_op_rafael", "Rafael Costa", "Payments Regulatory Advisor", "FinTech", 0.73, 0.81, False),
        ("usr_op_camila", "Camila Reyes", "Biotech Licensing Executive", "Biotech", 0.86, 0.83, False),
        ("usr_op_dominic", "Dominic Vale", "Compute Capital Broker", "AI Infrastructure", 0.70, 0.76, False),
    ]
    for op_id, name, cover_title, cover_ind, base_attr, base_soph, is_hero in operative_specs:
        if is_hero:
            attr = base_attr
            soph = base_soph
        else:
            attr = round(min(0.98, max(0.55, base_attr + rng.uniform(-0.04, 0.04))), 3)
            soph = round(min(0.98, max(0.55, base_soph + rng.uniform(-0.04, 0.04))), 3)
        users.append(
            User(
                id=op_id,
                name=name,
                title=cover_title,
                company_id=None,
                level=None,
                department=None,
                team=None,
                manager_id=None,
                is_operative=True,
                operative_profile=OperativeProfile(
                    cover_title=cover_title,
                    cover_industry=cover_ind,
                    attractiveness=attr,
                    cover_sophistication=soph,
                ),
            )
        )

    return users


def _build_edges(users: list[User], rng: random.Random) -> list[SocialEdge]:
    users_by_id = {u.id: u for u in users}
    edges: list[SocialEdge] = []
    seen_pairs: set[frozenset[str]] = set()
    edge_counter = 1

    def add_edge(
        u1: str,
        u2: str,
        label: str,
        family_subtype: FamilySubtype | None = None,
        family_status: FamilyStatus = FamilyStatus.NONE,
        claimed_by: str | None = None,
        age_days: int | None = None,
    ) -> bool:
        nonlocal edge_counter
        if u1 == u2:
            return False
        pair = frozenset({u1, u2})
        if pair in seen_pairs:
            return False
        # Hard invariant: Chloe must have zero 1-hop connections at Vanguard Bio
        other = u2 if u1 == "usr_chloe_vance" else (u1 if u2 == "usr_chloe_vance" else None)
        if other is not None and users_by_id[other].company_id == "comp_vanguard":
            return False

        seen_pairs.add(pair)
        days = age_days if age_days is not None else rng.randint(180, 2400)
        created_at = REFERENCE_TIME - timedelta(days=days)
        edges.append(
            SocialEdge(
                id=f"edge_{edge_counter:04d}",
                user_a=u1,
                user_b=u2,
                relationship_label=label,
                family_subtype=family_subtype,
                family_status=family_status,
                claimed_by=claimed_by,
                is_divorced=False,
                created_at=created_at,
            )
        )
        edge_counter += 1
        return True

    # 1. Explicit Hero & Family Graph (covering all 8 Wright subtypes + >=2 unverified + >=1 in_law)
    curated_edges: list[tuple[str, str, str, FamilySubtype | None, FamilyStatus, str | None, int]] = [
        ("usr_chloe_vance", "usr_richard_vance", "uncle", FamilySubtype.AUNT_UNCLE, FamilyStatus.VERIFIED, None, 2200),
        ("usr_chloe_vance", "usr_tessa_vance", "first cousin", FamilySubtype.FIRST_COUSIN, FamilyStatus.VERIFIED, None, 2100),
        ("usr_chloe_vance", "usr_catherine_vance", "parent", FamilySubtype.PARENT_CHILD, FamilyStatus.VERIFIED, None, 2500),
        ("usr_chloe_vance", "usr_arthur_vance", "grandfather", FamilySubtype.GRANDPARENT_GRANDCHILD, FamilyStatus.VERIFIED, None, 2500),
        ("usr_catherine_vance", "usr_richard_vance", "sibling", FamilySubtype.SIBLING, FamilyStatus.VERIFIED, None, 2500),
        ("usr_tessa_vance", "usr_catherine_vance", "niece", FamilySubtype.NIECE_NEPHEW, FamilyStatus.VERIFIED, None, 2100),
        ("usr_chloe_vance", "usr_diana_vance", "first cousin once removed", FamilySubtype.FIRST_COUSIN_ONCE_REMOVED, FamilyStatus.VERIFIED, None, 1900),
        ("usr_richard_vance", "usr_stripe_dir_fin", "brother-in-law", FamilySubtype.IN_LAW, FamilyStatus.VERIFIED, None, 1600),
        # Unverified claims (>= 2)
        ("usr_chloe_vance", "usr_marcus_vance", "alleged cousin, unverified", FamilySubtype.FIRST_COUSIN, FamilyStatus.UNVERIFIED, "usr_marcus_vance", 420),
        ("usr_apex_ic1_eng", "usr_apex_vp_eng", "alleged niece/nephew, unverified", FamilySubtype.NIECE_NEPHEW, FamilyStatus.UNVERIFIED, "usr_apex_ic1_eng", 280),
        ("usr_loomis_ic1_inv", "usr_loomis_ceo", "alleged cousin, unverified", FamilySubtype.FIRST_COUSIN_ONCE_REMOVED, FamilyStatus.UNVERIFIED, "usr_loomis_ic1_inv", 310),
        # Chloe's non-family connections (Priya rotting + Stripe classmate + Apex/Loomis peers)
        ("usr_chloe_vance", "usr_priya_nair", "college friend", None, FamilyStatus.NONE, None, 1450),
        ("usr_chloe_vance", "usr_sofia_alvarez", "college classmate", None, FamilyStatus.NONE, None, 1300),
        ("usr_chloe_vance", "usr_stripe_sr_des", "design hackathon teammate", None, FamilyStatus.NONE, None, 620),
        ("usr_chloe_vance", "usr_loomis_mgr_plat", "summer internship peer", None, FamilyStatus.NONE, None, 540),
        ("usr_chloe_vance", "usr_apex_sr_fin", "college finance club", None, FamilyStatus.NONE, None, 980),
        # Additional verified family ties across companies for graph richness
        ("usr_dave_miller", "usr_apex_dir_fin", "trusted deputy", None, FamilyStatus.NONE, None, 1400),
        ("usr_dave_miller", "usr_apex_ceo", "golf partner", None, FamilyStatus.NONE, None, 1650),
        ("usr_apex_dir_sales", "usr_apex_sr_sales", "sibling", FamilySubtype.SIBLING, FamilyStatus.VERIFIED, None, 2200),
        ("usr_meridian_vp_inf", "usr_meridian_pm", "sister-in-law", FamilySubtype.IN_LAW, FamilyStatus.VERIFIED, None, 1400),
        ("usr_vanguard_vp_rd", "usr_vanguard_sr_sci", "mentor", None, FamilyStatus.NONE, None, 1100),
        ("usr_vanguard_dir_reg", "usr_vanguard_mgr_clin", "first cousin", FamilySubtype.FIRST_COUSIN, FamilyStatus.VERIFIED, None, 2000),
        ("usr_loomis_vp_cap", "usr_loomis_mgr_inv", "uncle", FamilySubtype.AUNT_UNCLE, FamilyStatus.VERIFIED, None, 2100),
        ("usr_stripe_dir_eng", "usr_richard_vance", "former coworker", None, FamilyStatus.NONE, None, 1500),
        ("usr_priya_nair", "usr_meridian_vp_res", "research collaborator", None, FamilyStatus.NONE, None, 950),
    ]
    for u1, u2, label, fsub, fstat, claimed, age in curated_edges:
        add_edge(u1, u2, label, fsub, fstat, claimed, age)

    # 2. Intra-company ties (team/department & cross-team colleagues)
    employees_by_comp: dict[str, list[User]] = {}
    for u in users:
        if u.company_id is not None and not u.is_operative:
            employees_by_comp.setdefault(u.company_id, []).append(u)

    colleague_labels = [
        "teammate",
        "close colleague",
        "cross-functional partner",
        "former project lead",
        "mentor",
    ]
    for comp_id, emps in employees_by_comp.items():
        # Connect reporting pairs and same-department colleagues
        for emp in emps:
            if emp.manager_id is not None:
                add_edge(emp.id, emp.manager_id, "reporting colleague")
        # Add randomized intra-company colleague edges
        pairs = [(emps[i].id, emps[j].id) for i in range(len(emps)) for j in range(i + 1, len(emps))]
        rng.shuffle(pairs)
        target_intra = rng.randint(24, 30)
        added = 0
        for u1, u2 in pairs:
            if added >= target_intra:
                break
            e1, e2 = users_by_id[u1], users_by_id[u2]
            lbl = "teammate" if e1.team == e2.team else rng.choice(colleague_labels)
            if add_edge(u1, u2, lbl):
                added += 1

    # 3. Cross-company social ties (college, weddings, conferences) among non-operatives
    non_ops = [u for u in users if not u.is_operative and u.id != "usr_chloe_vance"]
    cross_labels = [
        "college friend",
        "wedding guest",
        "conference peer",
        "former coworker",
        "alumni network",
        "angel syndicate co-investor",
    ]
    attempts = 0
    target_total = rng.randint(265, 315)
    while len(edges) < target_total - 10 and attempts < 2000:
        attempts += 1
        a, b = rng.sample(non_ops, 2)
        if a.company_id == b.company_id and a.company_id is not None:
            continue
        add_edge(a.id, b.id, rng.choice(cross_labels))

    # 4. Sparse plausible cover ties for operatives (1-2 each, never to Chloe or Vanguard except Biotech op)
    operatives = [u for u in users if u.is_operative]
    company_emps = [u for u in users if not u.is_operative and u.company_id is not None]
    for op in operatives:
        assert op.operative_profile is not None
        cov_ind = op.operative_profile.cover_industry
        candidates = [
            e
            for e in company_emps
            if (cov_ind == "Biotech" and e.company_id == "comp_vanguard")
            or (cov_ind != "Biotech" and e.company_id != "comp_vanguard")
        ]
        rng.shuffle(candidates)
        count = 0
        for cand in candidates:
            if count >= 2:
                break
            if add_edge(op.id, cand.id, "conference acquaintance", age_days=rng.randint(60, 240)):
                count += 1

    return edges


def _build_messages(
    users: list[User],
    edges: list[SocialEdge],
    rng: random.Random,
) -> list[Message]:
    users_by_id = {u.id: u for u in users}
    messages: list[Message] = []
    msg_counter = 1

    # "Bad texters" — dry, formal register across all threads (Phase 2 baseline normalization)
    bad_texters = {
        "usr_dave_miller",
        "usr_stripe_dir_fin",
        "usr_vanguard_vp_clin",
        "usr_loomis_ceo",
    }

    def add_msg(sender: str, recipient: str, content: str, days_ago: float) -> None:
        nonlocal msg_counter
        ts = REFERENCE_TIME - timedelta(days=days_ago)
        messages.append(
            Message(
                id=f"msg_{msg_counter:04d}",
                sender_id=sender,
                recipient_id=recipient,
                content=content,
                timestamp=ts,
            )
        )
        msg_counter += 1

    # Designate rotting non-family edges & one-way cold outreach edges deterministically
    non_family_edges = [
        e
        for e in edges
        if e.family_subtype is None
        and frozenset({e.user_a, e.user_b}) != frozenset({"usr_chloe_vance", "usr_priya_nair"})
    ]
    rng.shuffle(non_family_edges)
    rotting_edge_ids = {e.id for e in non_family_edges[:8]}
    cold_edge_ids = {e.id for e in non_family_edges[8:13]}

    for edge in edges:
        pair = frozenset({edge.user_a, edge.user_b})
        edge_age_days = max(10, int((REFERENCE_TIME - edge.created_at).total_seconds() / 86400.0))

        # Hero thread: Chloe <-> Priya Nair (rotting since March 2026)
        if pair == frozenset({"usr_chloe_vance", "usr_priya_nair"}):
            for chloe_sends, text, days_ago in PRIYA_MARCH_THREAD:
                s = "usr_chloe_vance" if chloe_sends else "usr_priya_nair"
                r = "usr_priya_nair" if chloe_sends else "usr_chloe_vance"
                add_msg(s, r, text, float(days_ago))
            continue

        # One-sided unverified claim: Marcus Vance -> Chloe Vance (low reciprocity, stiff/pushy)
        if pair == frozenset({"usr_chloe_vance", "usr_marcus_vance"}):
            add_msg("usr_marcus_vance", "usr_chloe_vance", "Hey cousin! Would love to reconnect and grab coffee soon.", 110.0)
            add_msg("usr_marcus_vance", "usr_chloe_vance", "Circling back on connecting as family on NepoLink — check your pending requests!", 48.0)
            add_msg("usr_marcus_vance", "usr_chloe_vance", "Let me know if you can confirm our family tie before Friday.", 18.0)
            continue

        # Cold outreach edges (1-way spam with 0 or 1 brush-off)
        if edge.id in cold_edge_ids:
            initiator, target = (edge.user_a, edge.user_b) if rng.random() < 0.5 else (edge.user_b, edge.user_a)
            for idx in range(3):
                days_ago = rng.uniform(12.0 + idx * 14, min(float(edge_age_days), 80.0))
                add_msg(initiator, target, rng.choice(COLD_OUTREACH_MESSAGES), days_ago)
            if rng.random() < 0.4:
                add_msg(target, initiator, rng.choice(COLD_BRUSH_OFFS), rng.uniform(5.0, 11.0))
            continue

        # Rotting non-family edges (all messages >= 95 days old)
        if edge.id in rotting_edge_ids:
            min_days = min(float(edge_age_days), 100.0)
            max_days = min(float(edge_age_days), 280.0)
            if max_days < min_days:
                max_days = min_days
            n_msgs = rng.randint(2, 4)
            for idx in range(n_msgs):
                s, r = (edge.user_a, edge.user_b) if idx % 2 == 0 else (edge.user_b, edge.user_a)
                days_ago = rng.uniform(min_days, max_days)
                add_msg(s, r, rng.choice(WARM_FRIEND_BANTER if rng.random() < 0.5 else CORPORATE_NORMAL), days_ago)
            continue

        # Standard / Family / Bad-texter threads
        is_verified_family = edge.family_status == FamilyStatus.VERIFIED
        involves_chloe = "usr_chloe_vance" in pair
        involves_bad_texter = edge.user_a in bad_texters or edge.user_b in bad_texters

        if is_verified_family and involves_chloe:
            n_msgs = rng.randint(5, 7)
        elif is_verified_family:
            n_msgs = rng.randint(3, 5)
        else:
            n_msgs = rng.randint(2, 4)

        max_window = min(float(edge_age_days - 1), 160.0)
        if max_window < 2.0:
            max_window = 2.0

        for idx in range(n_msgs):
            if involves_bad_texter:
                # Bad texter sends fewer/terser messages unless it's their trusted inner circle
                bad_u = edge.user_a if edge.user_a in bad_texters else edge.user_b
                other_u = edge.user_b if bad_u == edge.user_a else edge.user_a
                if idx % 3 == 0:
                    s, r = bad_u, other_u
                    is_inner = (
                        is_verified_family
                        or pair == frozenset({"usr_dave_miller", "usr_apex_dir_fin"})
                        or pair == frozenset({"usr_dave_miller", "usr_apex_ceo"})
                    )
                    text = rng.choice(DRY_WARM_INNER_CIRCLE if is_inner else DRY_BAD_TEXTER_REPLIES)
                else:
                    s, r = other_u, bad_u
                    text = rng.choice(CORPORATE_NORMAL)
            elif is_verified_family:
                s, r = (edge.user_a, edge.user_b) if idx % 2 == 0 else (edge.user_b, edge.user_a)
                text = rng.choice(WARM_FAMILY_BANTER)
            elif edge.relationship_label in {"college friend", "college classmate", "wedding guest", "design hackathon teammate"}:
                s, r = (edge.user_a, edge.user_b) if idx % 2 == 0 else (edge.user_b, edge.user_a)
                text = rng.choice(WARM_FRIEND_BANTER)
            else:
                s, r = (edge.user_a, edge.user_b) if idx % 2 == 0 else (edge.user_b, edge.user_a)
                text = rng.choice(CORPORATE_NORMAL)

            days_ago = rng.uniform(1.0, 28.0 if (is_verified_family and involves_chloe) else max_window)
            # Keep user endpoints valid
            assert s in users_by_id and r in users_by_id
            add_msg(s, r, text, days_ago)

    messages.sort(key=lambda m: m.timestamp)
    return messages


def _build_jobs() -> list[Job]:
    specs = [
        # Stripe (3 roles — Chloe has strong connections here)
        _JobSpec(
            "Staff Product Strategist",
            "comp_stripe",
            "usr_richard_vance",
            3,
            "Engineering",
            "Core Payments",
            "Drive cross-functional payment roadmap and partner directly with VP Engineering.",
        ),
        _JobSpec(
            "Product Designer, Checkout",
            "comp_stripe",
            "usr_stripe_dir_des",
            2,
            "Design",
            "Checkout Experience",
            "Craft conversion-obsessed checkout flows alongside our Staff Design team.",
        ),
        _JobSpec(
            "Merchant Growth Associate",
            "comp_stripe",
            "usr_stripe_vp_prod",
            2,
            "Product",
            "Merchant Growth",
            "Own onboarding experiments for high-growth enterprise merchants.",
        ),
        # Apex Cloud (3 roles)
        _JobSpec(
            "Strategic Finance Manager",
            "comp_apex",
            "usr_dave_miller",
            3,
            "Finance",
            "FP&A",
            "Lead SaaS gross-margin forecasting and board reporting under VP Finance.",
        ),
        _JobSpec(
            "Senior Platform Engineer",
            "comp_apex",
            "usr_apex_dir_eng",
            2,
            "Engineering",
            "Platform",
            "Scale multi-tenant control planes for enterprise cloud deployments.",
        ),
        _JobSpec(
            "Enterprise Account Executive",
            "comp_apex",
            "usr_apex_dir_sales",
            2,
            "Sales",
            "Enterprise",
            "Manage Fortune 500 expansion cycles across North America.",
        ),
        # Meridian AI (3 roles)
        _JobSpec(
            "Applied AI Product Lead",
            "comp_meridian",
            "usr_priya_nair",
            3,
            "Research",
            "Alignment & Eval",
            "Translate foundation model evaluations into enterprise deployment workflows.",
        ),
        _JobSpec(
            "ML Systems Engineer",
            "comp_meridian",
            "usr_meridian_dir_inf",
            2,
            "Engineering",
            "Training Infra",
            "Optimize distributed training kernels across multi-node GPU clusters.",
        ),
        _JobSpec(
            "Developer API Product Manager",
            "comp_meridian",
            "usr_meridian_vp_inf",
            3,
            "Product",
            "Developer API",
            "Shape inference pricing, rate limits, and developer experience.",
        ),
        # Loomis Capital (3 roles)
        _JobSpec(
            "Venture Platform Associate",
            "comp_loomis",
            "usr_diana_vance",
            2,
            "Portfolio",
            "Founder Network",
            "Coordinate executive talent introductions across Series A/B portfolio companies.",
        ),
        _JobSpec(
            "Early-Stage Investment Associate",
            "comp_loomis",
            "usr_loomis_prin",
            2,
            "Investments",
            "Early Stage",
            "Source technical founders in AI infrastructure and fintech.",
        ),
        _JobSpec(
            "Investor Relations Analyst",
            "comp_loomis",
            "usr_loomis_vp_port",
            1,
            "Operations",
            "Investor Relations",
            "Prepare LP quarterly letters and annual meeting materials.",
        ),
        # Vanguard Bio (3 roles — Chloe has ZERO connections here)
        _JobSpec(
            "Senior Bioinformatics Scientist",
            "comp_vanguard",
            "usr_vanguard_vp_rd",
            2,
            "R&D",
            "Genomics",
            "Build high-throughput sequence alignment pipelines for target discovery.",
        ),
        _JobSpec(
            "Clinical Trial Operations Manager",
            "comp_vanguard",
            "usr_vanguard_vp_clin",
            3,
            "Clinical",
            "Phase II Ops",
            "Oversee Phase II multi-site oncology trial execution and FDA filings.",
        ),
        _JobSpec(
            "Regulatory Affairs Specialist",
            "comp_vanguard",
            "usr_vanguard_dir_reg",
            2,
            "Clinical",
            "Compliance",
            "Author IND submissions and coordinate clinical quality audits.",
        ),
    ]
    return [
        Job(
            id=f"job_{idx:03d}",
            title=s.title,
            company_id=s.company_id,
            hiring_manager_id=s.hiring_manager_id,
            level=s.level,
            department=s.department,
            team=s.team,
            description=s.description,
        )
        for idx, s in enumerate(specs, start=1)
    ]


def _build_posts(users: list[User], edges: list[SocialEdge], rng: random.Random) -> list[Post]:
    chloe_neighbors: set[str] = set()
    chloe_family: set[str] = set()
    for e in edges:
        if e.user_a == "usr_chloe_vance":
            chloe_neighbors.add(e.user_b)
            if e.family_status == FamilyStatus.VERIFIED:
                chloe_family.add(e.user_b)
        elif e.user_b == "usr_chloe_vance":
            chloe_neighbors.add(e.user_a)
            if e.family_status == FamilyStatus.VERIFIED:
                chloe_family.add(e.user_a)

    family_authors = [
        "usr_richard_vance",
        "usr_tessa_vance",
        "usr_arthur_vance",
        "usr_catherine_vance",
        "usr_diana_vance",
    ]
    conn_authors = [uid for uid in sorted(chloe_neighbors - chloe_family)]
    stranger_authors = [
        u.id
        for u in users
        if not u.is_operative and u.id != "usr_chloe_vance" and u.id not in chloe_neighbors
    ]
    rng.shuffle(stranger_authors)

    posts: list[Post] = []
    post_idx = 1

    def add_post(author_id: str, content: str, days_ago: float) -> None:
        nonlocal post_idx
        posts.append(
            Post(
                id=f"post_{post_idx:03d}",
                author_id=author_id,
                content=content,
                timestamp=REFERENCE_TIME - timedelta(days=days_ago),
            )
        )
        post_idx += 1

    for author_id, text in zip(family_authors, FAMILY_POSTS):
        add_post(author_id, text, rng.uniform(0.5, 10.0))

    for idx, text in enumerate(CONNECTION_POSTS):
        author_id = conn_authors[idx % len(conn_authors)]
        add_post(author_id, text, rng.uniform(1.0, 20.0))

    # Include 1 post from Dave Miller, 1 from Jenson Hwang, and 21 other stranger posts -> 35 total
    add_post(
        "usr_dave_miller",
        "Attending my fourth enterprise finance summit this year — why do SaaS NDAs still take six weeks for redlines?",
        rng.uniform(0.5, 6.0),
    )
    add_post(
        "usr_meridian_ceo",
        "Thrilled to be back at Meridian AI after a brief 11-day sabbatical. I should have been more careful with my LinkedIn DMs, and I'm deeply grateful to the board for reinstating me. Anyway, who's in Singapore or Taipei next week?",
        rng.uniform(0.3, 3.0),
    )
    for idx, text in enumerate(STRANGER_THOUGHT_LEADERSHIP[:21]):
        author_id = stranger_authors[idx % len(stranger_authors)]
        add_post(author_id, text, rng.uniform(0.2, 25.0))

    posts.sort(key=lambda p: p.timestamp, reverse=True)
    return posts


def generate_world(seed: int = SEED) -> WorldData:
    """Generate a complete, deterministic synthetic NepoLink world."""
    rng = random.Random(seed)
    companies = _build_companies()
    users = _build_users(rng)
    edges = _build_edges(users, rng)
    messages = _build_messages(users, edges, rng)
    jobs = _build_jobs()
    posts = _build_posts(users, edges, rng)

    return WorldData(
        seed=seed,
        reference_time=REFERENCE_TIME,
        companies=companies,
        users=users,
        edges=edges,
        messages=messages,
        jobs=jobs,
        posts=posts,
    )
