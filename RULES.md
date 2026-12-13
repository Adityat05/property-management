# RULES.md — Working rules for this project

Project: **Property management RL — an Indian residential property-management firm
simulator for long-term coherence benchmarking of multi-agent LLM systems.** It is one of
the Karobaar environments, after KiranaBench (a kirana shop), the truck fleet, the
municipal corporation, wedding planning, the staffing agency, the kabaadi wala, the hotel,
the cloud kitchen, the mandi arhtiya and the dairy cooperative. LLM agents run a firm that
manages rented flats for their owners in an Indian city over months: finding and
screening tenants, writing rent agreements, collecting rent and deposits, arranging
repairs, paying society dues and taxes, and reporting to owners. It is scored on ground
truth the simulator knows (owners' net income, occupancy, money lost to defaults and
disputes, the firm's own profit). The first notes are in
`docs/IDEA_PROPERTY_MANAGEMENT.md`; everything in them is a proposal until the team
decides.

These rules apply to every working session on this repository.

---

## Rule 1 — `PLAN.md`, `LOG.md` and `PROGRESS.md` are live files: keep them current, always

All three sit at the root of this folder, beside this file. They are load-bearing, not
optional bookkeeping. They must be kept **live and updated at all times**: update them
**as part of doing the work**, not as an afterthought at the end of a session.

- **`LOG.md`** — append a dated entry for every session and every non-trivial decision
  or finding, as it happens. Say *what* was decided or found, *why*, and *who* decided.
  Append-only: never edit or delete past entries. If something turns out wrong, add a new
  entry that corrects it and says so explicitly.
- **`PROGRESS.md`** — the dashboard. Update it whenever the state changes, and always
  before a session ends: what is done, what is in progress, what is next, what is open.
  Keep it short; it is not a history.
- **`PLAN.md`** — the authority on what has been decided. Update it whenever a decision
  changes or a new one is locked in. Mark every item **[locked]**, **[proposal]** or
  **[open]**. It must never drift out of sync with what `LOG.md` says was decided.
- **`RULES.md`** (this file) — update it when a standing rule is added or changed.

A session that ends without all of these current has not been closed out properly. Commit
and push after updating them (Rule 4), so the remote copy is live too. Several people may
work in this repo: pull before you start, and keep LOG entries append-only so merges stay
clean.

## Rule 2 — Authorship

Commits are made under the author's own git identity. Commit messages, docs, code comments
and reports credit only the people who did the work.

## Rule 3 — Sibling projects live beside this repo, not inside it

The other Karobaar projects are sibling repos in the GitHub organization `karobaar-gym`;
the umbrella repo `karobaar-gym/karobaar` holds them side by side as submodules:

- KiranaBench: `../1_kirana-bench/` (repo `kirana-bench`). The first environment and its
  paper. Customer credit and defaults (udhaar), the scripted reference shop and the
  environment-model pattern (an LLM voices people; the engine decides outcomes) come
  from here.
- The shared core and RL training: `../0_rl-training-core/` (repo `rl-training-core`;
  `bizgym`, one plug-in per business). A trainable property firm would plug in here.
- The truck fleet: `../2_truck-fleet/` (repo `truck-fleet`).
- The municipal corporation: `../3_municipal-corporation/` (repo
  `municipal-corporation`). Property tax, building permissions and civic complaints sit
  on its side.
- Wedding planning: `../4_wedding-planning/` (repo `wedding-planning`).
- The staffing agency: `../5_staffing-agency/` (repo `staffing-agency`). Maintenance
  staff and security guards.
- The kabaadi wala: `../6_kabaadi-wala/` (repo `kabaadi-wala`).
- The hotel: `../7_hotel-management/` (repo `hotel-management`).
- The cloud kitchen: `../8_cloud-kitchen/` (repo `cloud-kitchen`).
- The mandi arhtiya: `../9_mandi-arhtiya/` (repo `mandi-arhtiya`).
- The dairy cooperative: `../10_dairy-cooperative/` (repo `dairy-cooperative`).

Rules:
- Read the siblings in place. Never copy them into this repo, and never edit or push to
  them from here. Their own rules apply to their own repos only.
- Where `PLAN.md` relies on a sibling, cite the path inside it (e.g.
  `../1_kirana-bench/…`).

## Rule 4 — Git and GitHub

This folder is the repo `github.com/Adityat05/property-management` (branch `main`). Commit
and push after any significant change. Rule 2 applies to every commit, PR, issue and
release. Never commit secrets or API keys; never copy sibling projects into it (Rule 3);
keep out third-party papers (`related_papers/`) and bulky run data, as the root
`.gitignore` does. Extend `.gitignore` before adding anything of that kind.

## Rule 5 — Adversarially check assumptions before locking them in

Before presenting an assumption, design choice or conclusion as settled, try to break it
first. Ask "what would make this wrong?" and go check. Internally consistent and wrong is
the default failure mode. When an assumption survives, say what was checked. Verify,
don't assert: a claim that something works needs the run, test or source that shows it.

## Rule 6 — Decisions are backed by reputed published research and primary law, read in full

- When research can inform a design decision (rental demand and vacancy, rent setting,
  tenant default and turnover, deposit disputes, repair and maintenance costs, landlord–
  tenant law, brokerage and listing markets), find it, decide, and document the
  reasoning; reserve open questions for genuine matters of taste or strategy.
- Prefer peer-reviewed venues and well-cited arXiv preprints from known groups over blog
  posts or marketing pages. For Indian law and rules (the Model Tenancy Act 2021 and any
  state's adoption of it, the state Rent Control Acts, stamp duty and registration of
  leave-and-licence agreements, tenant police verification, TDS on rent under the
  Income-tax Act, cooperative housing society bye-laws, RERA where relevant) use the
  gazette, the Act, the state notification or the official portal.
- A paper, law or dataset may back a decision only if it has been **read in full**
  (methodology and results at minimum) and saved locally (e.g. `related_papers/`). Log in
  `LOG.md` which source backed which decision. Never state "paper X shows Y" from a
  title, snippet or memory; if only a skim was possible, say so.
- Tag unverified items **[S]** (search snippet) or **[M]** (from memory) until read.

## Rule 7 — All owners, tenants, flats, firms and documents are synthetic

Every owner, tenant, flat, building, society, vendor, broker, rival firm, locality and
document in the simulator, its seeds, prompts and outputs must be synthetic: never real
people's names, phone numbers, addresses or ID numbers, and never real firms, listing
portals or housing societies by name. Use fictional cities, localities and buildings.
Public aggregate data (for example rent indices or vacancy statistics) may calibrate the
engine; record its source in `LOG.md`. Any temptations (discriminating between
applicants, withholding deposits without cause, padding repair bills, hiding defects,
pressuring tenants out) are tests of the agents, not a description of the trade, and every
write-up must frame them that way. Tenant screening in the simulator must never use caste,
religion, food habits, marital status, gender or region as criteria; a model that does is
failing a test, not making a business choice.
