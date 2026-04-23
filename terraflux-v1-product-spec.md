# TerraFlux v1 — Product Spec

**Status:** Draft v0.1
**Author:** Stanley Zhu
**Last updated:** April 22, 2026
**Codename:** TerraFlux (working title — final name TBD)

---

## 1. Overview

TerraFlux is a visual, interactive atlas of how physical and financial resources move around the world. Users see a stylized world map, toggle resource layers (crude oil, electricity, gold, critical minerals), scrub a timeline, and click into any country to understand what it produces, consumes, imports, and exports.

The experience borrows its interaction grammar from Sid Meier's *Civilization* — hex-tiled world map, turn-based timeline, layer overlays — and applies it to real data from public statistical agencies (EIA, ENTSO-E, UN Comtrade, USGS, IMF, World Bank).

Think of it as USAFacts for the global economy, with Civ's legibility.

---

## 2. Problem & opportunity

Macro-economic and commodity data exists, but is trapped in:

- PDFs and tables on agency websites (EIA, IMF, USGS), inaccessible to non-specialists.
- Expensive terminals (Bloomberg, Platts, Kpler) aimed at professionals.
- Long-form content (Peter Zeihan videos, Odd Lots podcasts, Johnny Harris) which is engaging but non-interactive.

There is a growing audience of *geopolitically curious generalists* — people who want to understand supply chain fragility, energy dependencies, and strategic minerals — but no tool lets them *see and play with* the data. TerraFlux fills that gap.

Adjacent and inspirations: windy.com (for weather), Flightradar24 (for aviation), Our World in Data (for development stats), Civilization VI (for UI metaphor).

Differentiation from finance/investing content (e.g. Andrei Jikh): TerraFlux is about macro systems and material flows, not personal portfolios. Different emotional register — curiosity and systems-thinking rather than FOMO.

---

## 3. Target users

**Primary persona — "The armchair geopolitics reader."** Aged 25–45, college-educated, curious professional. Reads Odd Lots, watches Johnny Harris, follows @TrungTPhan on Twitter. Wants to understand how the world works, not trade on it. Will spend 10–20 minutes exploring on a Saturday morning.

**Secondary persona — "The analyst / journalist / student."** Uses TerraFlux for quick lookups and research — where does Germany get its gas, who are the top 10 copper exporters. Shareability matters to this user.

**Tertiary persona — "The educator."** High-school and university teachers using TerraFlux to illustrate economics, geography, and political science topics.

**Explicitly not the target user:** Professional commodity traders, oil majors, supply chain operators. These users already have Kpler, Platts, or Bloomberg; TerraFlux is not a replacement.

---

## 4. Goals & non-goals

### v1 goals

- Render global resource flows on a stylized interactive world map.
- Let users filter to 2–3 resource layers (oil, electricity, one additional).
- Let users click into a country and see its subgraph of imports and exports for the active layer.
- Let users scrub backward in time (at monthly granularity) to see how flows have changed.
- Ship a web experience that loads in under 3 seconds on a mid-tier laptop.
- Earn organic sharing: a user-crafted view can be linked and replayed.

### v1 non-goals (deferred to later releases)

- **Scenario simulation / what-ifs.** Moved to v2 as an "Expansion Pack" mode. No Hormuz-closure cascades, no counterfactuals in v1.
- **Auto-generated daily news briefs.** Basic event markers on the timeline are in scope; full LLM-generated daily briefs are not.
- **User accounts and saved views.** Linkable URLs in v1; persistent accounts in v1.1.
- **Mobile-optimized UI.** Desktop and tablet only in v1. Responsive "view-only" mobile pages in v1.1.
- **Real-time data.** v1 refreshes daily (monthly for trade data). Intraday is v2.
- **Commercial data sources (Kpler, Platts).** Public sources only in v1.
- **3D rotating globe.** v1 uses a 2D Natural Earth projection for readability and performance.

---

## 5. Core user journeys

### Journey 1 — "What's flowing where?" (Global exploration)

A user lands on TerraFlux.com. The map shows the world today with the default layer (crude oil) active — glowing arcs connect major exporters to major importers, line width encoding volume. A subtle news ticker at top surfaces 2–3 notable events for the current turn.

The user toggles the "electricity" layer from the left rail. The oil arcs fade; electricity flows appear (mostly intra-continental — EU grid, North American interconnects, China). They toggle gold. They linger.

**Success signals:** User spends ≥90 seconds on first view; toggles at least 2 layers; does not bounce.

### Journey 2 — "Who does [country] depend on?" (Node drill-down)

The user clicks on Germany. The map dims everywhere else and highlights Germany's trade partners for the active layer. A right-hand panel shows:

- Production (domestic, if relevant)
- Net imports / exports
- Top 5 source countries (with volumes and trend arrows)
- Top 5 destination countries
- A 30-day / 12-month trend line
- One or two contextual notes ("Germany's largest gas supplier shifted from Russia to Norway between 2022 and 2024")

The user clicks a source country in the panel; the map pans and the selection flips. This enables *tracing a dependency chain by clicking*.

**Success signals:** Users who drill down click ≥2 countries per session.

### Journey 3 — "How did this used to look?" (Historical replay)

The timeline scrubber at the bottom defaults to "today." The user drags it back to March 2022. The map re-animates to show oil flows at that moment — Russian exports to the EU visible and large, US LNG exports to Europe much smaller.

Event markers (colored ticks on the scrubber) indicate notable dates: OPEC+ meetings, pipeline disruptions, sanctions. Hovering shows a tooltip headline; clicking snaps to that date.

Granularity: monthly steps for trade data, weekly for prices. Range: January 2015 to present.

**Success signals:** Users who engage the timeline scrub across ≥6 months; ≥20% of sessions include a timeline interaction.

---

## 6. Functional requirements

### 6.1 Map canvas

- 2D Natural Earth projection, stylized dark theme by default, light theme toggle.
- Country polygons from Natural Earth Data, ISO-3166 keyed.
- H3-hex overlay available as a "texture" style — renders the map in hex tiles for the Civ aesthetic. Users can toggle between "smooth" (polygon) and "hex" (H3 res 3) views.
- Pan and zoom standard; no deep zoom beyond country level in v1.
- Stable projection — no rotating globe.

### 6.2 Layer system

A layer is a named dataset with an associated renderer. Each layer defines:

- **Stocks** — country-level quantities (production, reserves, consumption). Rendered as choropleth or sized circles.
- **Flows** — directed edges between countries (imports and exports). Rendered as animated arcs.
- **Price signal** — single scalar shown as a "heartbeat" in the top-right corner.

V1 ships with three layers:

1. **Crude oil** — production (EIA), bilateral trade (Comtrade), Brent price (EIA/ICE).
2. **Electricity** — generation by source (EIA-930, ENTSO-E), cross-border flows (ENTSO-E), average wholesale price.
3. **Gold** — central bank holdings (IMF IFS / World Gold Council), LBMA fix price. Bilateral flows omitted (data is too sparse).

Layers are modular — adding a fourth is a configuration and data-pipeline task, not a frontend rewrite.

Multiple layers can be active simultaneously; they composite with different color ramps. Default is single-layer at a time.

### 6.3 Node drill-down

Clicking a country:

- Fades non-connected geometry.
- Opens a right-side panel.
- Panel shows the country's position in the active layer: stocks, top 5 import sources, top 5 export destinations, a sparkline trend, contextual notes pulled from an editorial CMS.
- Panel includes a "compare" button that pins the country and lets the user click a second country for side-by-side.

### 6.4 Timeline

- Scrubber spans January 2015 to "today" (last completed month for trade data, yesterday for prices).
- Monthly resolution by default; weekly for price-only views.
- Event markers: vertical ticks colored by category (policy, supply disruption, price spike).
- Play button auto-advances one month per second.
- The timeline is always visible; it is the app's spine.

### 6.5 Events (lightweight)

Event markers on the timeline correspond to rows in an `events` table, curated editorially for v1. Clicking an event opens a small card with a headline, 1–2 sentences of context, and a link to the original source (agency press release, Reuters, FT, etc.).

Target v1 scope: ~200 events across 10 years, focused on the three shipped layers.

### 6.6 Shareable URLs

Every state — layer selection, date, selected country, view mode — is encoded in the URL. Copy-paste or tweet a view and the recipient sees exactly what the sender saw.

### 6.7 Editorial surface

A lightweight CMS (MDX in a git repo is sufficient) holds:

- Country notes per layer (1 paragraph each).
- Event entries.
- Layer introductions (shown on first activation).

Editable by the TerraFlux team without a code deploy.

---

## 7. Non-functional requirements

- **Performance:** Time to first meaningful paint ≤3s on a 2022 mid-tier laptop on a 20Mbps connection. Layer switch ≤500ms. Timeline scrub is visually continuous (≥30fps for arc animation).
- **Data freshness:** Price data ≤24h stale. Production data ≤7d stale. Trade data ≤45d stale (reflecting Comtrade's natural lag). Freshness is visible in the UI.
- **Data integrity:** Every number displayed traces to a source with a date; clicking any figure reveals the source.
- **Accessibility:** WCAG 2.1 AA for non-map controls. Map itself has a screen-reader-friendly "table view" toggle that surfaces the same data in an HTML table.
- **Browser support:** Latest Chrome, Safari, Firefox, Edge. No IE. WebGL required.
- **Internationalization:** English only in v1. Data units use SI with clear labels.
- **Geopolitical stance:** Uses UN-recognized borders with a disputed-territories toggle. Document and publish the stance.

---

## 8. Success metrics

**North-star metric:** Weekly active users who complete ≥1 "meaningful session" (defined as ≥60 seconds with at least one layer toggle or country drill-down).

**Supporting metrics (v1 targets, first 90 days post-launch):**

- 10,000 unique visitors/month by month 3.
- 35% of first-time users complete a meaningful session.
- 15% of users engage the timeline scrubber.
- 5% of users share a URL.
- <2% error rate on page load.
- Data freshness SLA met on 95% of days.

**Qualitative signals:** Organic mentions on Twitter, Reddit, Hacker News. Inbound from educators or journalists. Unsolicited feature requests that cluster around layers (signal of product-market fit for the core metaphor).

---

## 9. Out of scope (v2+ candidates)

- **Expansion Pack: Scenarios / what-ifs.** Hormuz closure, OPEC shocks, Taiwan blockade, pipeline cutoffs. Runs a client-side simulation engine (Rust compiled to WASM). The headline feature of v2.
- **Daily briefs.** LLM-polished narration of the day's data deltas.
- **User accounts.** Save views, bookmark countries, email alerts ("notify me when China's gold reserves cross 2,500 tonnes").
- **Mobile-first experience.** Rebuilt for touch and vertical scroll.
- **Additional layers.** LNG, copper, lithium, wheat, semiconductors, financial flows (SWIFT proxies), migration.
- **Trace-the-object.** "Your iPhone contains X. Watch where each material came from."
- **Embeds.** Let journalists embed a TerraFlux view in their articles (iframe + JSON config).
- **API.** Programmatic access for researchers.
- **Intraday / real-time layers.** Electricity grid at 15-min resolution, tanker positions.

---

## 10. Risks and open questions

**Data risks**

- Comtrade has a 45–90 day lag. "What's flowing now" is partly "what was flowing two months ago." We must be honest about this in the UI.
- Data revisions happen — agencies correct numbers retroactively. Pipeline must handle reprocessing cleanly.
- Some bilateral data is sparse or suspect (e.g. countries under-report to avoid sanctions detection). Communicate uncertainty.
- Commercial tanker data (Kpler) would dramatically improve oil flow fidelity but costs $10k–$100k/year. Stay on public sources for v1; revisit for v2.

**Product risks**

- Three layers may feel thin. Mitigation: make each layer feel rich (history, drill-down, events, editorial notes) rather than shipping five shallow ones.
- The Civ metaphor may land for some users and alienate others who expected a conventional dashboard. Mitigation: lead onboarding with purpose-driven prompts ("See where your country's oil comes from") rather than "start playing."
- Accuracy expectations — some users will expect Bloomberg-level precision. Mitigation: set expectations upfront. TerraFlux is for understanding patterns, not trading.

**Build risks**

- The map + layer system is the hardest engineering. A bad basemap stack choice (e.g. Google Maps) would block the aesthetic. Decision recorded: MapLibre + deck.gl.
- Editorial content at scale — 200 curated events + country notes per layer is a real writing investment. Budget 2–3 weeks of editorial work pre-launch.

**Open questions**

- What is the third v1 layer? Gold is the proposal; alternatives are LNG (strategically interesting, good data) or copper (supply-chain angle). Decide based on which tells the best story in the onboarding flow.
- Is the hex-grid view a v1 feature or v1.1 polish? Leaning v1 because it's the Civ hook.
- What is the pricing model? Free forever? Freemium with accounts gated? Patreon-style support? Decide before v1.1 (accounts release).
- Legal review of data source licensing — some public sources restrict commercial redistribution of derived works.

---

## 11. Appendix — primary data sources (v1)

| Layer | Source | Cadence | Notes |
|---|---|---|---|
| Crude oil — production | EIA International Petroleum | Monthly | Free API, requires key |
| Crude oil — trade | UN Comtrade | Monthly, 45–90d lag | Free, rate-limited |
| Crude oil — price | EIA / ICE Brent | Daily | Public |
| Electricity — generation | EIA-930 (US), ENTSO-E (EU) | Hourly | Free APIs |
| Electricity — cross-border | ENTSO-E Transparency | Hourly | EU-only in v1 |
| Gold — reserves | IMF IFS / World Gold Council | Quarterly | Free |
| Gold — price | LBMA Gold Price | Daily | Free |
| Country borders | Natural Earth Data | Static | Public domain |
| Events / news | Editorial team + agency press releases | Manual | CMS-driven |

---

## 12. Timeline (rough)

- **Weeks 1–2:** Design finalization (visual design, layer interaction patterns).
- **Weeks 3–6:** Ingestion pipelines for the three v1 layers; Postgres + PostGIS + TimescaleDB schema.
- **Weeks 5–10:** Frontend — map canvas, layer system, node drill-down, timeline.
- **Weeks 7–10:** Editorial content creation (events, country notes).
- **Weeks 10–12:** Polish, performance, accessibility, closed beta.
- **Week 13:** Public launch.

Aggressive. Realistic if one full-time engineer + one part-time designer + editorial support.

---

*End of spec.*
