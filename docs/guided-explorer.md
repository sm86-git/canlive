# CanLive guided explorer

## Goal and audience

A first-time visitor should understand what CanLive compares, see the map and try a useful question without entering financial details. A returning visitor should be able to resume a shortlist. The existing explorer remains the home page. The experience works in English and Canadian French, from a narrow phone to a desktop, under the existing GitHub Pages subpath.

Success means a visitor can get from the welcome area to a relevant list, map or budget in one action, identify why an area ranked highly, compare up to three areas and inspect where the estimates came from. No account, tracking, new remote service or scoring model is required.

## 1. First visit and navigation

Use the existing cream, ink and pine palette, serif display type and compass mark. Place a compact introduction immediately below the header. Preserve a usable portion of the map. Avoid a full-screen takeover. Keep the top navigation compact, with shortcuts to Explore and My budget, Compare, Share, How it works, About the data and language. On small screens preserve List, Map and Details. Move secondary navigation into the guide where necessary.

**Find your place in Canada.** See what it costs to live there, how long it takes to get to work and how well the neighbourhood fits your life. Include the 1,463-area, 10-metro coverage, free access, open data and no-account explanation. Include three distinct intentions.

| Visitor intent | Action | Destination |
| --- | --- | --- |
| I want to move | Find my match | Preferences with starter profiles, weights and must-haves |
| What can I afford? | My budget | Budget with income, down payment and office days |
| I’m exploring | Explore the map | Current map with existing colours and filters |

A close control collapses the introduction without changing the scenario. Starting an action dismisses it. Keep How it works available for reopening, including on repeat visits. Resizing the introduction must resize the map. Keyboard focus must follow the action. Normal exploration should remain possible without dismissing the introduction.

## 2. How it works

Provide a keyboard-accessible guide with a clear close control, Escape support and focus return. Keep paragraphs short and steps actionable.

1. Choose a metro. Set housing, workplace and travel mode using Filters. Enter income and office days in Budget. Adjust priorities and hard limits in Preferences.
2. Explore the ranked list and map. Changing a colour layer changes the display. Select an area for costs, travel times, score components and local indicators. Explain the difference between a hard limit and an affordability warning.
3. Add two or three areas with Compare. Change metros to compare across cities. Explain that a shared link can include financial inputs. Give a separate route to data and methodology.

## 3. Interactive examples

Examples are working actions backed by the existing filters and scoring engine. Label the scope and what changes. Preserve unrelated household details, language and the shortlist. Reset search and region on examples that start a metro-wide search. Clear incompatible hard filters explicitly for fresh example searches. Never manufacture observations or select a made-up candidate.

| Question | Behaviour | Verification |
| --- | --- | --- |
| What fits a two-bedroom budget of $2,500? | Renting, two bedrooms, $2,500 ceiling on housing **plus travel** | Only verifiable totals at or below the cap match. Disclose that this differs from rent alone. |
| Can I buy on $150,000? | Condo scenario with $150,000 gross income. Open Budget. | Income, financing assumptions and estimated costs are editable. No approval claim. |
| What is within 30 minutes by transit? | Current metro’s first destination, Union in GTA. Set a 30-minute limit. | Missing routes and longer trips fail. No silent mode change. |
| Which places suit schools and parks? | Prioritize schools and green space with weights, without a common metro crime cutoff. | A shared metro indicator cannot disqualify the entire metro. Disclose missing local exam results. |
| How do Toronto and Ottawa compare? | Compare named examples High Park-Swansea and Glebe-Dows Lake as two-bedroom rentals with downtown travel. | Show the actual comparison with costs and travel where available. Preserve any existing shortlist. Identify these as two neighbourhoods. |
| What if I work from home three days? | Set two office days, ensure at least one commuter and show Budget. | Recalculate costs using the existing office-day logic. |
| How do renting and buying compare here? | Use selected or first eligible area and open Overview. | Show existing monthly spread and assumptions or explain insufficient evidence. |

Search examples should surface the best eligible result, never a stale excluded area. If nothing matches, explain how to relax the filter. Manual exploration of excluded areas remains available. A user's explicit selection from a shared link must remain inspectable.

## 4. Score and evidence

Show the score out of 100, band and competition rank among eligible areas in the active metro. Ties share rank. Excluded areas have no eligible rank. Text search and region browsing do not change the metro comparison group. Explain the weighted score as a fit measure rather than a percentage of needs met. Show actual strongest and weakest weighted dimensions with a route to the full breakdown. Never hard-code strengths.

Describe Statistics Canada, CMHC, local government, school and transit data. Distinguish zone rents from neighbourhood observations, benchmarks from listings and commute estimates from guarantees. Link to the existing metro-specific sources, periods and method. Expose housing source geography and period where available.

## 5. Repeat visits and privacy

Remember dismissal on this browser. Offer an explicit option to remember the current setup and shortlist on this device. Explain that a saved setup includes financial values. Provide a forget action. Use a versioned, validated snapshot of existing share parameters. Save only after opt-in, refresh it as settings and comparisons change, and never store search text. No server writes. Explicit share parameters take precedence over saved settings. Visiting a shared example cannot silently overwrite a personal setup. Ignore corrupt or blocked storage and retain a working explorer.

## 6. Verification and delivery

- Test first load, dismissal, reopening, translated content, keyboard interaction, focus and mobile navigation.
- Test all seven examples, preserving the shortlist, no matches, tie ranks, missing evidence, and metro changes.
- Verify storage on, off, unavailable and invalid. Test link precedence and a fresh browser.
- Run the static build, JS and Python suites and browser checks at desktop and phone widths. Inspect the first screen for overlap. Maintain the existing data contracts and share URLs.
- Verify the current main head and publish the tested changes to main in one update. Leave data refreshes separate.
