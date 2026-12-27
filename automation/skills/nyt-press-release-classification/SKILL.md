---
name: nyt-press-release-classification
description: Use when evaluating NYCNYT press releases from nytcO.com for Category/Type/Controversial/Relevant labels, requiring full-text reading of ALL 3,389 items in the NYT URL CSV pipeline.
---

# NYT Press Release Classification

## Overview

Rule-based classification system for New York Times Co press releases. Each item must be evaluated using BOTH storyTitle AND fullText fields - never title-only or reference CSV only matching.

## Priority Chain (first match wins)

1. **statement** - Official NYT statements/position on lawsuits, controversies, policy positions
2. **fact_check** - Fact-checking pieces addressing claims about NYT  
3. **award** - Awards/honors won BY the Times organization or its work
4. **feature** - Long-form content celebrating or explaining NYT coverage/work
5. **staff_announcement** - Hires, promotions, departures within NYT org
6. **company_update** - Catch-all: products, events, business news

## Type Classification (URL + content signals)

- `/cooking/` URL → `cooking`  
- `/audio/` URL → `audio` 
- Opinion/letters → `opinion`
- NYT Games puzzles/connections → `games`
- Content about "joins the desk", hires, promotions → `newsroom`
- Wirecutter products → `product`
- Everything else → `other/don't know`

## Controversial Flag (Y/N)

**Y if:** Lawsuit content appears in title or text, EEoc mentions, legal challenge context, ethical dilemma/accusations against NYT

**N for everything else.

## Relevant Flag (Y/N)

**Always Y - all press releases are defined as relevant to NYT operations.**

## Labeling Process (MUST evaluate ALL items from full content)

1. Read BOTH storyTitle AND fullText for each row
2. Apply priority chain to Category using combined text signals, not just title matching
3. Use URL path detection first for Type (highest precision), then content signals
4. Scan fullText for Controversial signals if not found in title
5. Set Relevant = 'Y' for all items

## Common Errors (avoid these)

- Using only `labeling_test.csv` cross-reference mapping without reading actual content
- Defaulting to `company_update` for staff announcements where "joins the desk" or similar signals appear in text
- Missing awards where specific award names appear but title-only matching would miss them
- Over-flagging fact_checks (very rare signal set)

## Full Signal Patterns

### statement primary_signals: 'eeoc lawsuit', 'categorically rejects allegations'

### fact_check primary_signals: 'claims about our american medical', 'false claims about our'

### award strong signals: 'pulitzer prize', 'emmy nomination', 'emmy winning in', 'emmy honors for', 'national book award winner in 20', 'james c. goodale first amendment award', 'gwen ifill press freedom', 'polk awards for journalism', 'awarded at the', 'recognized with the

### feature primary_signals: 'celebrates 175 years', 'behind our award-winning work'

### staff_announcement primary_signals: 'joins the desk', 'is named deputy', 'promoted to', 'returns to', 'hired as', 'joins ', 'step down after'

### company_update primary_signals: 'game available to public', 'new tool available', 'we have introduced', 'app launch', 'daily expands', 'dealbook summit at jazz', 'annual dealbook summit', 'fellowship class'