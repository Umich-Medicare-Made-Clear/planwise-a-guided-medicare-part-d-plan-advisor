# Cost engine

`scripts/cost_engine.py` estimates what a person would pay in 2026 on each of the 12 Michigan stand-alone drug plans. Rechelle built it (Nov 14 to Dec 6). The changes since then that let every plan get an estimate are listed in the root `CHANGES.md`. Earlier versions of this doc are in `archive/Planwise_Nov28_Handoff.zip`.

It doesn't rank plans. The app does that in `app/utils/ranking.py`.

## What it does

`compare_plans(intake)` takes the intake record (`tier1`, `tier2`, `tier3`), checks the drugs and pharmacy, and returns one result per plan with:

- monthly premium, deductible, yearly premium, yearly drug cost and yearly total
- a cost for each month and a dated ledger of every fill
- `flags`: things we assumed or couldn't check (see below)
- `counted_toward_cap` and `cap_reached_on` for the $2,100 limit

Money is worked out with `Decimal` and saved as strings.

## Scope

- 2026 plans, CMS Q3 data, retail fills at one pharmacy, full-year use.
- Pills only: tablets, capsules, extended and delayed release, chewable, dissolving, under the tongue and films. Inhalers, injections, liquids, eye drops, creams and packs are left out of the total and listed in `not_included`, since their CMS price isn't per unit.
- No Extra Help pricing. People who have it get an estimate without it and an `extra_help_not_applied` flag. The app ranks them by premium instead.

## Fills and prices

- Fills start Jan 1 and repeat every 30, 60 or 90 days: 13, 7 or 5 full fills. The last one can run into 2027.
- Price of a fill = the larger of (CMS average unit price x quantity + the pharmacy's dispensing fee) and the pharmacy's floor price. This isn't an exact pharmacy quote, and prices stay at Q3 2026 for the whole year.
- What the person pays comes from the plan's copay or coinsurance for the tier, phase, days supply and preferred or standard pharmacy. A copay is never more than the price.
- One deductible is shared across all drugs. When a fill crosses it, the deductible part is paid first and the copay or coinsurance applies to the rest.

## The $2,100 limit

Once what counts toward the limit reaches $2,100, the person pays $0 for the rest of the year. The fill that crosses it is split.

- Basic plans (6 of ours): what the person pays counts.
- Enhanced plans (the other 6): the plan's extra help also counts, up to what the person would have paid on the standard benefit ($615 deductible, then 25%). When the plan doesn't lower a fill, only what the person pays counts. So each fill counts the bigger of the two.

The plan type comes from `reference.plan_landscape`.

## Flags

The engine estimates every plan it can. When something is unknown or needs the plan's ok, it still estimates and adds a flag with a code, the drug and a plain message:

| Code | What we did |
|---|---|
| `prior_authorization`, `step_therapy` | Priced as if approved |
| `over_quantity_limit` | Priced at what the person takes |
| `negotiated_price` | Priced normally. If the plan has no negotiated drug fee, the brand fee is used, like Plan Finder |
| `pharmacy_fee_estimated` | Brand and generic fees differ and the drug isn't reviewed: brand fee for brand products, generic fee for generics |
| `indication_coverage` | Flag only |
| `not_covered` | The plan doesn't cover the drug. Priced at full price (average price per pill on the plans that cover it, plus the fee). It doesn't count toward the deductible or the limit |
| `pharmacy_out_of_network` | Same as `not_covered`, for every drug on that plan |
| `not_included` | Not a pill, left out of the total |
| `price_from_30_day` | The plan has no 60 or 90 day price for the drug. Its 30-day price per pill is used |
| `rule_from_30_day` | The plan has no 60 or 90 day copay or coinsurance for the tier. The 30-day one is used for each 30 days |
| `extra_help_not_applied` | The person has or may have Extra Help |

A plan gets no estimate only when the CMS data for it doesn't give one clear answer (no single matching price or payment rule for a drug, or an unknown flag value), or when its plan type is missing and the cap could matter. Those plans have `null` totals with a reason and an `issue_code`, never $0.

## Run and test

From `planwise_data/`:

```sh
python scripts/cost_engine.py                       # runs evidence/integrated_intake_example.json
python scripts/cost_engine.py --profile PATH --output PATH
python -m unittest discover -s tests
```

`python run.py test` from the repo root runs these tests and the app tests. `scripts/development_profiles.py` builds the test variations (30/60/90 day fills, mixed fills, no drugs, a wrong strength, Extra Help).

## Known limits

- Not checked against Medicare Plan Finder.
- No Extra Help drug pricing, mail order, insulin or vaccine special rules.
- Full prices for uncovered drugs are on the low side. Real cash prices are usually higher.
- The 60 and 90 day schedules buy more pills in the year than the 30 day one (450 and 420 days vs 390), so the same drug looks a little more expensive on longer fills.

## References

- CMS final 2026 Part D redesign instructions: https://www.cms.gov/newsroom/fact-sheets/final-cy-2026-part-d-redesign-program-instructions
- Full 2026 instructions (HHS copy): https://www.hhs.gov/guidance/sites/default/files/hhs-guidance-documents/CMS/final_calendar_year_2026_part_d_redesign_program_instructions_g.pdf
- CMS final 2025 instructions (how supplemental benefits count): https://www.cms.gov/files/document/final-cy-2025-part-d-redesign-program-instructions.pdf
- CMS 2026 quarterly file methodology: https://data.cms.gov/sites/default/files/2025-10/cf6b8476-ca42-48c6-9fc4-281b08c6ea87/Methodology-SPUF-2026.pdf
- CMS record layout: https://data.cms.gov/sites/default/files/2025-10/83da019f-fa24-483e-87de-cc089780a6a5/SPUFRecordLayout-2026.pdf
