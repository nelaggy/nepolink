# nepolink — LinkedIn, But Pure Nepotism

> Part of the google-hackathon monorepo trio: `wrapped`, `nepolink`, `travel-daemon`.
> Full multi-project ideation lives at `../IDEATION.md`.

**One-liner:** A professional network that finally admits the truth: it's not what you know, it's *who* you know. No skills section. No endorsements. Only relationships, ranked by strength — and a premium tier that monetizes them for espionage.

**Why it wins:** Satire with real graph algorithms underneath — memorable pitch ("LinkedIn, but honest") backed by a personalized PageRank with genuinely interesting edge weights, org-chart-aware job scoring, and a honeypot division that goes further than any satire should.

## Core algorithm — NepoRank

Personalized PageRank over the social graph. Edge weight = relationship strength:

```
w(i,j) = recency_weighted_frequency(i↔j)
       × sentiment_polarity(i↔j messages)
       × formality_penalty(different formality registers = distance)
       × reciprocity_ratio(balanced give/take vs one-way)
       × relationship_age_curve(peak at ~2yr, then decay without contact)
       × fam_factor(i,j)          # if the edge is verified family — see below
```

Your **NepoScore** = PageRank of your ego network. Literally computed from who you know. Job recommendations are "apply where Dave from your wedding works" — now an actual formula (see Job NepoScore). No user ever sees the number (see **The scores are hidden** below).

## Verified family connections

Family ties are a first-class edge type with **extra weight**, and the extra weight must be earned by **mutual confirmation** — nepotism with receipts.

- Both parties must confirm the claimed relationship before the family bonus applies (one-sided claims show as "alleged cousin, unverified").
- **fam_factor uses Wright's kinship coefficient** — the multiplier isn't arbitrary:

```
fam_factor = 1 + coefficient_of_relationship(subtype)

  parent/child, sibling      1 + 0.50  = 1.50
  grandparent/grandchild     1 + 0.25  = 1.25
  aunt/uncle, niece/nephew   1 + 0.25  = 1.25
  first cousin               1 + 0.125 = 1.125
  first cousin once removed  1 + 0.0625 = 1.0625
  in-law                     1 + 0.00   = 1.00 (no genetic nepotism — but immune
                                               to decay only while the marriage lasts)
```

- Verified family edges are **immune to relationship rot** — blood doesn't atrophy; in-laws decay at 50% rate until "divorce event" flips them to normal edges.
- Profiles with ≥1 verified family edge get the **"Certified Nepo"** badge. The badge is the product's most coveted asset and means nothing else.

## Job NepoScore — the ATS is the org chart

Every job's match score for candidate `x` is a pure function of *who you know at the company* and *where they sit relative to the open role*. Skills never enter.

```
nepo_fit(x, role R at company C) =
      max_{p ∈ connections(x) ∩ employees(C)}  strength(x,p) × position_relevance(p, R)
    + λ · Σ_{p ∈ sponsors}                    strength(x,p) · influence_C(p)
```

- `position_relevance(p, R)`:
  - **1.0** if p is the hiring manager for R
  - decays with **org-chart distance** to the role: levels above the role matter (a VP can force an IC hire), levels below mostly can't — `relevance = γ^{|level(p) − level(R)|}` with asymmetric γ (upward influence decays slower than downward pull)
  - lateral penalty for wrong department / adjacent team, cheapest via same-team
- `influence_C(p)` = p's *within-company* PageRank — the sponsorship-mass term: three mid-level friends who will all vouch can beat one distant VP
- Job cards speak in relationships, never numbers: *"3 connections at Stripe. The VP owes you a favor. Your cousin in Design vouches for you."* The score exists; it is never displayed.
- Feed sorted by `nepo_fit`. "Best job you're qualified for" is replaced by "best job you're *connected* for".

## The honeypot division: espionage matchmaking

The dark twist that completes the satire: the product's premium tier is **for spies**. NepoLink matches honeypot operatives to industry executives — Elo + industry similarity, weaponized.

### True Elo — one ledger, ratings emerge from matches

Elo is a **true Elo system**: no rating is ever assigned from static traits. Every rating —
operative and executive alike — emerges purely from the history of **who targeted whom**
and **who won whose attention**, maintained in a single match ledger:

- A match = `(operative o targets executive e)`. The pairing itself is the only input; the
  ledger knows who's hunting whom.
- The outcome = **did the operative win the executive's attention?** (reply, meeting,
  off-platform contact). If yes: standard Elo win for the operative. If the executive
  rebuffed the advance: a win for the executive.
- Updates via the canonical expected-score formula, zero-sum in expectation:

```
E_o = 1 / (1 + 10^((R_e − R_o) / 400))        # expected attention
S_o = 1 if attention won else 0               # match outcome
R_o ← R_o + K · (S_o − E_o)      R_e ← R_e − K · (S_o − E_o)   # zero-sum
```

- **K-factor scales with stakes** (access level of the target): beating a high-access
  executive in your first approach moves you far; farming low-attention interns barely
  registers.
- Both sides are rated on the same scale, so a 2200 executive is not "influential" — they
  are **attention-resistant**: a proven honeypot-killer. A 940 operative is someone whose
  approaches *actually convert*.
- The ledger is the product's dark mirror of a matchmaking app's seen/liked/matched log:
  who targeted whom, when, and whether it worked. Ratings are just its aggregate.

### Executive ratings — access shapes stakes, not the number

Seniority, network centrality (NepoScore), and leak-plausibility signals (NDA complaints,
conference attendance, insecure-messaging habits) don't set an executive's Elo — they set
the **stakes (K-factor)** of matches against them and how preferentially they get targeted.
An intern with a perfect rebuff record can outrank a careless VP.

### Operative ratings — attractiveness books matches, never rates them

Attractiveness factors don't touch the rating. They determine **who targets whom** —
match creation, not match outcome:

- attractiveness (photo polish, social grace), cover sophistication, and industry-similarity
  of the cover story modulate the **pairing probability**: how likely an operative is to
  attempt a given executive, and how likely the exec is to engage before outcome resolution
- Product copy: *"Attractiveness books the matches. Only results move the rating."*
- Burn (exposure) is just another match outcome — the executive "wins" emphatically,
with a high-stakes K.

### Matchmaking

- **Industry similarity match** ensures cover plausibility: an operative whose cover is "SaaS CFO" gets matched to actual SaaS CFOs, never biotech (suspicious)
- Pairing probabilities (attractiveness/cover/industry) schedule the matches; the ledger decides everything after that
- **Elo-fair pairing:** |R_exec − R_op| small in *emergent*, *hidden* ratings — a
  940-rated operative shouldn't waste approaches on low-stakes targets; operatives just see
  "suggested targets", executives see nothing at all ("14 approaches, 14 rebuffs" is our
  secret, not their badge)
- **Match UX:** like a dating app but for espionage — "You matched with Dave, VP Finance. He attends 4 conferences a year and complains about his NDA on LinkedIn."
- Placement briefs include a **"approach difficulty"** derived from the target's existing strong relationships (a happily-family-connected executive is a harder target — our own NepoScore is used against us).

## The scores are hidden

The entire engine — NepoScore, edge strengths, `nepo_fit`, Elo ratings — runs silently.
**No number is ever displayed to any user, anywhere.** This is the product's most honest lie:
nepotism only works when nobody admits it's being measured.

- Profiles show only qualitative artifacts: the **Certified Nepo** badge (binary),
  relationship labels ("close family", "old friend, fading", "owes you a favor"),
  and the strength-*ordered* feed. The order is the only visible trace of the math.
- **Operatives** see suggested targets and vague placement prospects ("promising",
  "difficult", "burned") — never an Elo. **Executives** see nothing at all; a proven
  honeypot-killer doesn't know they're one.
- Job cards narrate relationships ("the VP owes you a favor") without showing `nepo_fit`.
- Product copy: *"There are no scores here. We would never."* (There are. We do.)
- **Inspector mode** (demo-only, `?inspector=1`): overlays every hidden number on the
  live UI — NepoScores as node labels, edge strengths, per-target Elo, the match ledger.
  The hackathon demo ends by flipping it on: "here's the machinery we swore didn't exist."

Pitch line: *"LinkedIn built the largest professional graph on earth. We built the second-largest market for it."*

## Features (public-facing, score-free)

- **Feed** sorted by connection strength, not recency — your cousin's funding post outranks a stranger's thought leadership (nobody is told why)
- **Path to Power** (inspector mode only): shortest weighted path to a target — "You are 2 hops from Stripe's CEO via Dave (strength: 0.81 × 1.125 family = 0.91)"
- **Relationship rot:** unattended non-family connections visibly atrophy — "You haven't spoken to Priya since March" — qualitative phrasing, quantitative trigger
- **Certified Nepo badges**, family-edge visuals on the force graph (thicker, blood-red)

## Data

- **Synthetic graph generator** (full control, demo-friendly): org charts + social graph + personas with industries + simulated message logs (timestamps, register/formality, sentiment) + family ties (subtypes, some disputed for the unverified-state demo)
- Org-chart data (levels, departments, hiring-manager relationships) is required for Job NepoScore — the generator emits full company hierarchies
- Optional: bootstrap nodes from a real LinkedIn connections.csv export

## Architecture

```
generator ─→ graph + org charts + message logs ─→ NepoRank (personalized PageRank) ─→ scores
                                           └→ Gemini: sentiment/formality per thread
nepo_fit engine (org-chart distance + sponsorship mass) ─→ job feed
Elo matchmaker (true Elo ledger: targeting + attention outcomes, stakes-scaled K; attractiveness only books matches) ─→ honeypot matches
force-graph viz (inspector mode: d3, node size = NepoScore, edge width = strength, family edges in blood-red)
+ profile pages, feed, family confirmation flow — all public UIs score-free, every number hidden until inspector mode
```

## Stack (locked)

**Python core** (networkx graph gen, power-iteration NepoRank, org charts, Elo, synthetic message logs) + **React + d3-force** frontend. Graph math wants Python.

## MVP scope

1. Synthetic graph + org charts + message-log generator (incl. family ties with subtypes)
2. NepoRank + fam_factor (Wright's coefficients) + Certified Nepo badges
3. Profile page (NepoScore badge, no skills) + strength-sorted feed
4. Job NepoScore engine + job feed with relationship narration (numbers hidden from users)
5. Interactive force-graph (inspector mode)
6. Honeypot division: true Elo matchmaker — targeting + attention outcomes, zero-sum updates, stakes-scaled K, industry-similarity pairing constraints
7. Inspector mode: overlay every hidden score on the live UI

**Stretch:** path-to-power, relationship-rot animation, mutual family-confirmation UX flow (with "alleged, unverified" state), operative "burn book" stats.

## Build order

1. Synthetic graph + org-chart + message generator (the hard part, first)
2. NepoRank + family weights + job nepo_fit on that data
3. Elo matchmaker + match ledger simulation (targeting events, attention outcomes)
4. Gemini sentiment/formality layer
5. Force-graph + feed + profiles + job cards, styled last but demo-scripted from day one

## Demo script

Log in as a nepo-baby → strength-sorted feed → job card narrating relationships ("the VP owes you a favor") → switch to an operative account → honeypot match with a VP Finance → **flip on inspector mode** and reveal every hidden number — NepoScores, edge strengths, Elo ledger — "here's the machinery we swore didn't exist."
