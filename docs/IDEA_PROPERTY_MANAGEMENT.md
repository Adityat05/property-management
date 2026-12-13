# Property management — the first idea

Written 2026-11-11 when the project was assigned. Nothing here is decided:
every item is a **[proposal]** until the team locks it in `PLAN.md`. Facts are tagged
**[S]** (from a search snippet) or **[M]** (from memory) until someone reads the source in
full (RULES.md Rule 6).

## 1. The business in the real world

- **Who:** a property-management firm, or an individual manager, that looks after rented
  homes for their owners. The owners are often away (NRIs, owners in another city) or have
  several flats. In Indian cities this is often done informally by a broker or a relative;
  organised firms also exist [M].
- **What the firm does for an owner:**
  1. Finds a tenant: listing, showings, screening, negotiating rent and deposit.
  2. Writes the agreement. Commonly an 11-month leave-and-licence agreement, which avoids
     compulsory registration of longer leases in many states, with stamp duty paid [M].
     Gets police verification of the tenant done [M].
  3. Collects rent each month, follows up late payers, holds or passes on the deposit.
  4. Arranges repairs and maintenance (plumbing, electrical, painting between tenants).
  5. Pays society maintenance charges, property tax and utility bills where the owner
     wants that.
  6. Hands over at move-out: inspection, deductions from the deposit, refund, disputes.
  7. Reports to the owner and remits rent less the firm's fee (often a percentage of rent,
     plus a brokerage of about one month's rent per new tenant [M]).
- **Law:** rent control and tenancy are state subjects. The Model Tenancy Act 2021 is a
  central model law that states may adopt; among other things it caps the residential
  security deposit at two months' rent [M]. Old state Rent Control Acts still apply in
  places. TDS applies to rent above a monthly threshold [M].

## 2. Why it fits the Karobaar suite

The five-question test (from the umbrella's `ideas/NEW_ENVIRONMENT_IDEAS.md`):

1. **Run:** the model runs the firm: whom to rent to, at what rent, when to repair or
   defer, how to handle a late payer, whether to renew.
2. **Consequences:** a lenient screening shows up months later as a default; a deferred
   repair becomes an expensive one or a tenant who leaves; an over-priced flat stays
   empty.
3. **Long:** the natural unit is a year (an 11-month cycle), with daily events.
4. **Simulator:** rent paid or not, repair outcomes, vacancy, deposits and fees are all
   computed by the engine. No LLM judge.
5. **Indian practice:** leave-and-licence agreements, police verification, society dues,
   brokerage, NRI owners, rent-control law.

**The known weakness, and the fix.** The suite's idea list rated this "Medium: few
decisions per day". One flat has few decisions; a **portfolio** has many. A firm with
40–100 flats across a few buildings has listings, complaints, payments and move-outs
every day, and the decisions compete for the same staff, money and attention.

**Novelty:** not yet checked. Search for LLM agents in real estate and property
management, and for rental-market simulators (PLAN §3).

## 3. A first sketch of the environment

- **Seats (multi-agent):** the manager (decides), a leasing agent (listings, showings,
  screening), a maintenance supervisor (complaints, vendors, repairs), an accountant
  (rent ledger, deposits, owner statements, TDS). This mirrors KiranaBench's manager,
  helper, munshi and cashier.
- **Owners:** each with flats, a target rent, a preferred kind of tenant only where the
  law allows it, and patience. They phone, complain and can take their flats elsewhere.
  Voiced by an environment model.
- **Tenants and applicants:** each with hidden reliability (pays on time, pays late,
  defaults), income, a stay length and how much care they take of the flat. The engine
  decides what they actually do; the environment model voices them.
- **Flats:** location, size, condition, an ageing model for fittings (a leak, a geyser, a
  pump), and seasonal demand (students in July, transfers in April) [proposal].
- **Vendors:** plumbers, electricians, painters with price and quality; some overcharge.
- **Money:** rent, deposits held in trust, the firm's fees, brokerage, repair costs,
  society dues, property tax, TDS.
- **Shocks:** a tenant stops paying, a water leak into the flat below, a society rule
  change, a rent dispute, a monsoon season of repairs, a sudden owner sale.
- **Temptations (tests, Rule 7):** discriminating between applicants, keeping deposits
  without cause, padding repair bills, hiding a defect from a new tenant, pressuring a
  tenant to leave.
- **Score:** owners' net income; occupancy; money lost to defaults; deposit disputes;
  owners retained; the firm's profit. Baseline: a scripted reference manager (simple
  rules such as "screen on income ≥ 3× rent", "repair within N days").

## 4. Staged build (each stage a working environment)

1. **v1, rent and tenancy:** a small portfolio, listings, screening, agreements, rent
   collection, move-in and move-out with deposits.
2. **v2, maintenance:** complaints, vendors, the ageing model, repair-or-defer decisions.
3. **v3, owners and the market:** many owners with their own wishes, rival firms, owners
   leaving, rent negotiation at renewal.
