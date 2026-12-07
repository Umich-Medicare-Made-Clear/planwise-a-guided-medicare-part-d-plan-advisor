"""Auditable 2026 cost prototype; unavailable results never become zero estimates.

Annual means 365 calendar days of purchases: Jan 1 and every selected 30/60/90 days
(13/7/5 full fills; the last fill can carry into 2027). Product eligibility is
checked from structured references and available plan/payment data. See docs/COST_ENGINE.md for boundaries.
"""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, timedelta
import json
import duckdb
from intake_data import validate_selected_medications, validate_pharmacy, normalize_medication, normalize_pharmacy

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'data/planwise.duckdb'
ZERO = Decimal('0')
CENT = Decimal('.01')
THRESHOLD = Decimal('2100')
STANDARD_DEDUCTIBLE = Decimal('615')  # 2026 defined standard benefit
STANDARD_COINSURANCE = Decimal('.25')
from product_support import product_support, dispensing_fee


def number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('Missing or invalid numerical input')
    out = Decimal(str(value))
    if not out.is_finite() or out < 0:
        raise ValueError('Numbers must be finite and nonnegative')
    return out


def money(value):
    return number(value).quantize(CENT, rounding=ROUND_HALF_UP)


def scheduled_dates(days_supply=30):
    if isinstance(days_supply, bool) or days_supply not in (30, 60, 90):
        raise ValueError("Supported fill lengths are 30, 60, or 90 days")
    start = date(2026, 1, 1)
    return [start + timedelta(days=d) for d in range(0, 365, days_supply)]


def payment(gross, rule):
    """Member share cannot exceed the modeled full prescription price."""
    gross = number(gross)
    kind = str(rule['type'])
    amount = number(rule['amount'])
    minimum, maximum = number(rule['minimum']), number(rule['maximum'])
    if kind == '1':
        due = amount
    elif kind == '2':
        if amount > 1:
            raise ValueError('Coinsurance must be a fraction between zero and one')
        if maximum and minimum > maximum:
            raise ValueError('Minimum payment exceeds maximum payment')
        due = max(gross * amount, minimum)
        if maximum:  # CMS zero maximum treated as no maximum; explicit assumption.
            due = min(due, maximum)
    else:
        raise ValueError('Retail payment option not offered or unknown')
    return money(min(gross, due))


def simulate(plan, drugs):
    """Shared deductible ledger, with the $2,100 yearly out-of-pocket cap.

Once the amount that counts toward the cap reaches $2,100, the member pays $0 for the
rest of the year. What counts depends on the plan type (drug_benefit_category, from
reference.plan_landscape):

- Basic plan: what the member pays.
- Enhanced plan: Medicare also counts the plan's extra help, up to what the member would
  have paid on the standard benefit ($615 deductible, then 25% of the price). For a $200
  fill after the deductible with a $10 copay, $50 counts. When the plan doesn't lower a
  fill (a $60 copay on that same fill), only the $60 the member pays counts. So each fill
  counts the bigger of the two.

The fill that crosses $2,100 is split: the member pays only the part before the cap.
Without a plan type we can't apply the cap, so we only estimate when the bigger number
stays under $2,100 for the year (the cap can't be reached either way).

Drugs with covered=False (the plan doesn't cover it, or the pharmacy is out of network)
cost the full price every fill. The plan pays nothing, so they don't go toward the
deductible or the cap, and the member keeps paying for them after the cap.
"""
    premium, deductible = money(plan['premium']), money(plan['deductible'])
    if deductible > 615:
        raise ValueError('Plan deductible exceeds the supported 2026 maximum')
    enhanced = {'Enhanced': True, 'Basic': False}.get(plan.get('drug_benefit_category'))
    annual_gross = sum((d['gross_per_fill'] * len(scheduled_dates(d.get('days_supply', 30))) for d in drugs), ZERO)
    remaining = deductible
    standard_left, counted, cap_date = STANDARD_DEDUCTIBLE, ZERO, None
    ledger = []
    events = [(day, d) for d in drugs for day in scheduled_dates(d.get('days_supply', 30))]
    for fill_date, drug in sorted(events, key=lambda e: (e[0], e[1]['ndc'])):
        gross = drug['gross_per_fill']
        if not drug.get('covered', True):
            ledger.append({'date': fill_date.isoformat(), 'ndc': drug['ndc'], 'days_supply': drug.get('days_supply', 30),
                           'medication_name': drug['medication_name'], 'covered': False,
                           'gross_cost': gross, 'deductible_paid': ZERO,
                           'post_deductible_payment': gross, 'member_payment': gross,
                           'deductible_remaining': remaining, 'counted_toward_cap': counted})
            continue
        before = remaining
        ded_paid = min(remaining, gross) if drug['deductible_applies'] else ZERO
        remaining -= ded_paid
        rest = gross - ded_paid
        # Full fixed copay on the post-deductible remainder, capped at that
        # remainder; no fractional copay assumption. See documented limit.
        rule = drug['rule']
        if before > 0 and not drug['deductible_applies']:
            rule = drug.get('pre_rule') or rule
        share = payment(rest, rule) if rest else ZERO
        due = money(ded_paid + share)
        # what this fill counts toward the $2,100 cap
        standard_ded = min(standard_left, gross)
        standard_left -= standard_ded
        standard = standard_ded + (gross - standard_ded) * STANDARD_COINSURANCE
        counts = due if enhanced is False else max(due, standard)
        if enhanced is not None and counts > THRESHOLD - counted:
            # crosses the cap, member pays the part before it
            part = (THRESHOLD - counted) / counts
            ded_paid, due = money(ded_paid * part), money(due * part)
            share = due - ded_paid
            counts = THRESHOLD - counted
        counted += counts
        if cap_date is None and counted >= THRESHOLD:
            cap_date = fill_date.isoformat()
        ledger.append({'date': fill_date.isoformat(), 'ndc': drug['ndc'], 'days_supply': drug.get('days_supply', 30),
                       'medication_name': drug['medication_name'], 'covered': True,
                       'gross_cost': gross, 'deductible_paid': ded_paid,
                       'post_deductible_payment': share, 'member_payment': due,
                       'deductible_remaining': remaining, 'counted_toward_cap': counted})
    if enhanced is None and counted >= THRESHOLD:
        raise ValueError('annual_limit_rules_unresolved: spending that counts toward the $2,100 cap could reach it; applying the cap needs the plan type (basic or enhanced)')
    medication_total = sum((r['member_payment'] for r in ledger), ZERO)
    monthly = []
    for month in range(1, 13):
        rows = [r for r in ledger if int(r['date'][5:7]) == month]
        drug_total = sum((r['member_payment'] for r in rows), ZERO)
        monthly.append({'month': month, 'premium': premium, 'medication_cost': drug_total,
                        'total': premium + drug_total})
    return {'annual_premium': premium * 12, 'annual_medication_cost': medication_total,
            'annual_total': premium * 12 + medication_total,
            'annual_gross_drug_cost': annual_gross,
            'deductible_paid': sum((r['deductible_paid'] for r in ledger), ZERO),
            'counted_toward_cap': counted, 'cap_reached_on': cap_date,
            'not_covered_cost': sum((r['member_payment'] for r in ledger if not r['covered']), ZERO),
            'monthly_costs': monthly, 'fill_ledger': ledger,
            'fill_count': len(ledger),
            'peak_monthly_total': max(r['total'] for r in monthly),
            'average_monthly_total': money((premium * 12 + medication_total) / 12)}


def query(con, sql, args=()):
    cur = con.execute(sql, args)
    names = [x[0] for x in cur.description]
    return [dict(zip(names, row)) for row in cur.fetchall()]


def rule_from(row, channel, scale=Decimal(1)):
    """scale is for using a 30-day rule on a longer fill: copays and min/max go up, coinsurance stays the same"""
    rule = {'type': row['cost_type_' + channel], 'amount': row['cost_amt_' + channel],
            'minimum': row['cost_min_amt_' + channel], 'maximum': row['cost_max_amt_' + channel]}
    if scale != 1:
        for k in ('minimum', 'maximum') + (('amount',) if str(rule['type']) == '1' else ()):
            if rule[k] is not None: rule[k] = number(rule[k]) * scale
    return rule


# Things we don't know or that need the plan's ok don't stop an estimate anymore. We estimate
# anyway and add a flag to the plan, so the app can say what we assumed and ranking still works.
def flag(output, code, med, message):
    output['flags'].append({'code': code, 'medication': med['medication_name'], 'message': message})


def fee_for(network, supply, med, tty, selected):
    """Pharmacy fee for one fill. Returns (fee, basis, estimated)."""
    if selected:
        value = network.get(f'selected_dispensing_fee_{supply}')
        if value is not None: return value, 'selected', False
        # plan finder uses the brand fee when the plan doesn't report one for negotiated drugs
        value = network.get(f'brand_dispensing_fee_{supply}')
        if value is not None: return value, 'brand_fee_for_selected_drug', True
    try:
        value, basis = dispensing_fee(network, supply, med)
        return value, basis, False
    except ValueError:
        # brand and generic fees differ and the drug isn't reviewed, go by the product type
        kind, other = ('brand', 'generic') if tty in ('SBD', 'BPCK') else ('generic', 'brand')
        value = network.get(f'{kind}_dispensing_fee_{supply}')
        if value is None: value = network.get(f'{other}_dispensing_fee_{supply}')
        return (value if value is not None else ZERO), f'{kind}_fee_from_product_type', True


def full_price(con, med, supply, network):
    """Price of one fill when the plan pays nothing (drug not covered or pharmacy out of network).

Average price per pill from the plans that do cover the drug, plus the pharmacy fee. The
real cash price at the counter is usually higher, so this is a low guess. Returns the
drug row for simulate(), or raises when no plan lists the drug.
"""
    price_sql = '''SELECT avg(unit_cost) AS unit_cost, min(tty) AS tty FROM clean.named_plan_drugs
        WHERE ndc=? AND rxcui=? AND days_supply=? HAVING count(*) > 0'''
    rows = query(con, price_sql, [med['ndc'], med['rxcui'], supply]) or query(con, price_sql, [med['ndc'], med['rxcui'], 30])
    if not rows: raise ValueError('Medication lacks unique formulary price match on any plan: ' + med['ndc'])
    unit_cost, tty = number(rows[0]['unit_cost']), rows[0]['tty']
    fee, fee_basis, floor = ZERO, 'none', ZERO
    if network:
        fee, fee_basis, _ = fee_for(network, supply, med, tty, False)
        floor = number(network['floor_price'])
    gross = money(max(unit_cost * number(med['quantity_per_fill']) + number(fee), floor))
    return {'ndc': med['ndc'], 'rxcui': med['rxcui'], 'medication_name': med['medication_name'],
            'quantity_per_fill': med['quantity_per_fill'], 'days_supply': supply, 'tier': None,
            'unit_cost': unit_cost, 'dispensing_fee': fee, 'dispensing_fee_basis': fee_basis,
            'floor_price': floor, 'gross_per_fill': gross, 'covered': False}


def yearly(drug):
    return money(drug['gross_per_fill'] * len(scheduled_dates(drug['days_supply'])))


def compare_plans(intake, db=DB):
    if not isinstance(intake, dict) or not isinstance(intake.get('tier1'), dict):
        return {'status': 'invalid_or_unsupported_input', 'errors': ['Profile must contain a tier1 record'], 'plans': []}
    t = intake['tier1']
    errors = []
    if t.get('lives_in_michigan') != 'Yes': errors.append('Michigan residence must be confirmed')
    # extra help drug pricing isn't in the mvp. we estimate without it and flag it on every plan
    if t.get('extra_help_status') not in ('No', 'Yes', "I don't know"): errors.append('Extra Help answer is required')
    meds = t.get('medications')
    if not isinstance(meds, list): meds = []; errors.append('Medication list is required')
    # forms we can't price yet (inhalers, liquids, injections...) are left out of the estimate
    # and flagged, instead of rejecting the whole profile
    priced, left_out = [], []
    for med in meds:
        try:
            if isinstance(med, dict) and isinstance(med.get('rxcui'), str): product_support(med)
            priced.append(med)
        except ValueError as exc:
            if 'unsupported_medication_type' in str(exc) or 'special_medication_rules' in str(exc): left_out.append(med)
            else: priced.append(med)  # validation below reports it
    meds = priced
    if meds:
        try:
            errors.extend(validate_selected_medications(meds))
        except (TypeError, KeyError, ArithmeticError):
            errors.append('Medication fields have invalid types; check identifiers, quantity and days supply')
    errors.extend(validate_pharmacy(t.get('pharmacy_location')))
    seen = set()
    for med in meds:
        if not isinstance(med, dict): continue
        if med.get('days_supply') not in (30, 60, 90): errors.append('Only 30-, 60-, and 90-day retail fills are supported')
        if med.get('assume_year_round_use') is not True: errors.append('This version requires year-round use')
        if not isinstance(med.get('ndc'), str) or not isinstance(med.get('rxcui'), str):
            errors.append('Medication identifiers must be strings'); continue
        if med.get('ndc') in seen: errors.append('Duplicate medication product requires clarification')
        seen.add(med.get('ndc'))
    metadata = {'pricing_basis': 'CMS-based estimate using proxy NDCs and plan-average unit costs',
                'package_specific_price': False, 'plan_year': 2026, 'source_release': 'Q3 2026',
                'schedule': '2026-01-01 then each medication’s selected 30/60/90-day interval through 2026-12-31; 13/7/5 full fills respectively',
                'validation': 'Prototype: internal arithmetic checks; not independently validated against Plan Finder',
                'not_included': [m.get('medication_name') for m in left_out],
                'assumptions': ['Extra Help is not applied, even if the person has it; no other payer contributions',
                    'Only pills (tablets, capsules, films) are priced; other forms are left out of the estimate and flagged',
                    'In-area retail pharmacy; unchanged medications, prices and enrollment all year',
                    'Price proxy = max(unit cost × quantity + supported dispensing fee, pharmacy floor price)',
                    'All simultaneous fills processed in National Drug Code order',
                    'No drug substitution, mail order, income surcharges or late-enrollment penalties',
                    'Annual premium is separate from drug spending and deductible payments',
                    '$2,100 yearly out-of-pocket cap applied using each plan’s CMS benefit type (basic or enhanced); the fill that crosses it is split',
                    'Drugs a plan doesn’t cover, and all drugs at a pharmacy outside its network, are priced at the average plan price per unit plus the pharmacy fee and don’t count toward the deductible or cap',
                    'No plan ranking or recommendation is produced'],
                'preferences': {'tier2': intake.get('tier2', {}), 'tier3': intake.get('tier3', {})}}
    if errors: return {**metadata, 'status': 'invalid_or_unsupported_input', 'errors': sorted(set(errors)), 'plans': []}
    meds=[normalize_medication(m) for m in meds]
    t={**t, 'medications':meds, 'pharmacy_location':normalize_pharmacy(t['pharmacy_location'])}
    metadata['normalized_intake']={**intake,'tier1':t}
    results = []
    with duckdb.connect(str(db), read_only=True) as con:
        years = {r['contract_year'] for r in query(con, 'SELECT DISTINCT contract_year FROM clean.formulary')}
        if years != {2026}: raise ValueError('Database must contain only the 2026 formulary snapshot')
        # plan type (basic or enhanced) from download_landscape.py, needed for the $2,100 cap
        has_types = query(con, "SELECT 1 FROM information_schema.tables WHERE table_schema='reference' AND table_name='plan_landscape'")
        plans_sql = ('SELECT p.*, l.drug_benefit_category FROM clean.plans p LEFT JOIN reference.plan_landscape l USING (contract_id,plan_id,segment_id)'
                     if has_types else 'SELECT *, NULL AS drug_benefit_category FROM clean.plans p')
        for plan in query(con, plans_sql + ' ORDER BY p.contract_id,p.plan_id,p.segment_id'):
            key = [plan[k] for k in ('contract_id', 'plan_id', 'segment_id')]
            output = {k: plan[k] for k in ('contract_id', 'plan_id', 'segment_id', 'plan_name', 'premium', 'deductible', 'drug_benefit_category')}
            output.update(status='estimate_unavailable', annual_total=None, annual_medication_cost=None,
                          annual_premium=money(plan['premium']) * 12, warnings=[], unavailable_reasons=[], flags=[])
            if t['extra_help_status'] == 'Yes':
                output['flags'].append({'code': 'extra_help_not_applied', 'medication': None,
                    'message': "You get Extra Help, but this estimate doesn't include it. With Extra Help you'd likely pay much less."})
            elif t['extra_help_status'] == "I don't know":
                output['flags'].append({'code': 'extra_help_not_applied', 'medication': None,
                    'message': "If you qualify for Extra Help you could pay much less. This estimate doesn't include it."})
            for med in left_out:
                output['flags'].append({'code': 'not_included', 'medication': med.get('medication_name'),
                    'message': "We can't estimate this kind of drug yet, so it's not in the total. Ask the plan what it costs."})
            drugs = []
            try:
                if plan['plan_suppressed_yn'] != 'N': raise ValueError('Plan suppressed or suppression status unknown')
                pharmacy_number = t['pharmacy_location']['pharmacy_number']
                network = query(con, 'SELECT * FROM clean.pharmacy_network WHERE contract_id=? AND plan_id=? AND segment_id=? AND pharmacy_number=?', key + [pharmacy_number])
                if len(network) > 1: raise ValueError('Selected pharmacy has no unique network match')
                in_network = len(network) == 1 and network[0]['pharmacy_retail'] == 'Y' and network[0]['in_area_flag'] == 1
                if meds and in_network:
                    n = network[0]
                    if n['preferred_status_retail'] not in ('Y', 'N'): raise ValueError('Unknown pharmacy preference status')
                    channel = 'pref' if n['preferred_status_retail'] == 'Y' else 'nonpref'
                    output['pharmacy_status'] = 'preferred' if channel == 'pref' else 'standard'
                elif meds:
                    # the plan won't pay at this pharmacy, everything is full price.
                    # fee and floor price come from another plan's contract with the same pharmacy
                    output['pharmacy_status'] = 'out_of_network'
                    other = query(con, '''SELECT * FROM clean.pharmacy_network WHERE pharmacy_number=? AND pharmacy_retail='Y'
                        ORDER BY in_area_flag DESC, contract_id, plan_id, segment_id LIMIT 1''', [pharmacy_number])
                    for med in meds:
                        drugs.append(full_price(con, med, int(med['days_supply']), other[0] if other else None))
                    total = sum((yearly(d) for d in drugs), ZERO)
                    output['flags'].append({'code': 'pharmacy_out_of_network', 'medication': None,
                        'message': f"Your pharmacy isn't in this plan's network, so the plan won't pay for your drugs there. "
                                   f"We estimated full price, about ${total:,.0f} a year, and it could be more."})
                for med in (meds if in_network else []):
                    supply = int(med['days_supply'])
                    price_sql = '''SELECT d.*,f.selected_drug_yn FROM clean.named_plan_drugs d
                        JOIN clean.formulary f ON d.formulary_id=f.formulary_id AND d.formulary_version=f.formulary_version
                          AND d.contract_year=f.contract_year AND d.ndc=f.ndc AND d.rxcui=f.rxcui
                        WHERE d.contract_id=? AND d.plan_id=? AND d.segment_id=? AND d.ndc=? AND d.rxcui=? AND d.days_supply=?'''
                    matches = query(con, price_sql, key + [med['ndc'], med['rxcui'], supply])
                    if not matches and supply != 30:
                        # unit price is per pill, so the 30-day row works for a longer fill
                        matches = query(con, price_sql, key + [med['ndc'], med['rxcui'], 30])
                        if len(matches) == 1:
                            flag(output, 'price_from_30_day', med, f"The plan doesn't list a {supply}-day price for this drug, so we used its 30-day price per pill.")
                    if not matches:
                        drugs.append(full_price(con, med, supply, n))
                        flag(output, 'not_covered', med, f"This plan doesn't cover this drug. You'd pay full price, about ${yearly(drugs[-1]):,.0f} a year, "
                                                         "and it doesn't count toward your deductible or the $2,100 cap.")
                        continue
                    if len(matches) != 1: raise ValueError(f'Medication lacks unique formulary/{supply}-day price match: ' + med['ndc'])
                    d = matches[0]
                    selected = d['selected_drug_yn'] != 'N'
                    if selected:
                        flag(output, 'negotiated_price', med, 'Medicare negotiated the price of this drug. Our estimate could be a little off.')
                    if query(con, 'SELECT 1 FROM clean.indications WHERE contract_id=? AND plan_id=? AND rxcui=?', key[:2]+[med['rxcui']]):
                        flag(output, 'indication_coverage', med, 'The plan may only cover this drug for some conditions. Ask the plan if it covers it for yours.')
                    if d['prior_authorization_yn'] != 'N':
                        flag(output, 'prior_authorization', med, "The plan needs your doctor to get approval before it covers this drug. We estimated the cost as if it's approved.")
                    if d['step_therapy_yn'] != 'N':
                        flag(output, 'step_therapy', med, "The plan may want you to try a different drug first. We estimated the cost as if this one is approved.")
                    if d['quantity_limit_yn'] == 'Y':
                        q, days = number(d['quantity_limit_amount']), number(d['quantity_limit_days'])
                        if days == 0 or number(med['quantity_per_fill']) / supply > q / days:
                            flag(output, 'over_quantity_limit', med, 'You take more than the plan usually covers. Your doctor may need to ask for an exception. We priced what you take.')
                        output['warnings'].append('Quantity limit checked as units/day; verify dispensing-specific limit for ' + med['ndc'])
                    elif d['quantity_limit_yn'] != 'N': raise ValueError('Unknown quantity-limit flag')
                    fee, fee_basis, fee_estimated = fee_for(n, supply, med, d['tty'], selected)
                    if fee_estimated:
                        flag(output, 'pharmacy_fee_estimated', med, "We estimated the pharmacy's fee for this drug.")
                    gross = money(max(number(d['unit_cost']) * number(med['quantity_per_fill']) + number(fee), number(n['floor_price'])))
                    rule_sql = '''SELECT * FROM clean.cost_sharing_days WHERE contract_id=? AND plan_id=? AND segment_id=? AND tier=? AND days_supply_days=? AND coverage_level=?'''
                    rule_days, scale = supply, Decimal(1)
                    rules = query(con, rule_sql, key + [d['tier'], supply, 1])
                    if not rules and supply != 30:
                        rules = query(con, rule_sql, key + [d['tier'], 30, 1])
                        if len(rules) == 1:
                            rule_days, scale = 30, Decimal(supply) / 30
                            flag(output, 'rule_from_30_day', med, f"The plan doesn't list what you pay for a {supply}-day fill on this drug's tier, so we used its 30-day amount for each 30 days.")
                    if len(rules) != 1: raise ValueError(f'No unique initial-coverage payment rule for {supply} days, tier {d["tier"]}')
                    r = rules[0]; rule = rule_from(r, channel, scale); payment(gross, rule)
                    if r['ded_applies_yn'] not in ('Y', 'N'): raise ValueError('Unknown deductible applicability')
                    pre = query(con, rule_sql, key + [d['tier'], rule_days, 0])
                    if len(pre) > 1: raise ValueError('Ambiguous pre-deductible rule')
                    pre_rule = rule_from(pre[0], channel, scale) if pre and r['ded_applies_yn'] == 'N' else None
                    if pre_rule: payment(gross, pre_rule)
                    drugs.append({'ndc': med['ndc'], 'rxcui': med['rxcui'], 'medication_name': med['medication_name'],
                                  'quantity_per_fill': med['quantity_per_fill'], 'days_supply': supply, 'tier': d['tier'],
                                  'unit_cost': d['unit_cost'], 'dispensing_fee': fee, 'dispensing_fee_basis': fee_basis,
                                  'floor_price': n['floor_price'], 'gross_per_fill': gross,
                                  'deductible_applies': r['ded_applies_yn'] == 'Y', 'rule': rule, 'pre_rule': pre_rule})
                output.update(simulate(plan, drugs))
                output.update(status='estimated_under_documented_assumptions', medication_inputs=drugs)
                output['warnings'].append('Uses average retail unit prices, not a pharmacy-specific price quote')
            except (ValueError, TypeError, ArithmeticError) as exc:
                output['unavailable_reasons'].append(str(exc))
            results.append(output)
    available = sum(p['annual_total'] is not None for p in results)
    for p in results:
        p['issue_codes'] = [issue_code(reason) for reason in p['unavailable_reasons']]
    return {**metadata, 'status': 'completed', 'plans': results,
            'coverage_summary': {'plans_considered': len(results), 'plans_estimated': available,
                'plans_unavailable': len(results) - available,
                'plans_estimated_with_flags': sum(p['annual_total'] is not None and bool(p['flags']) for p in results),
                'plans_with_uncovered_drugs': sum(any(f['code'] in ('not_covered', 'pharmacy_out_of_network') for f in p['flags']) for p in results),
                'complete_comparison': available == len(results)}}


def issue_code(reason):
    """Stable categories for summary/evaluation code; retain full reason text."""
    for code in ('selected_drug_rules_unresolved','dispensing_fee_classification_unresolved','dispensing_fee_missing_or_invalid','indication_specific_coverage_unresolved'):
        if code in reason:return code
    if 'annual_limit_rules_unresolved' in reason: return 'annual_limit_rules_unresolved'
    if 'payment rule' in reason: return 'missing_payment_rule'
    if 'price match' in reason: return 'missing_or_ambiguous_drug_price'
    if 'pharmacy' in reason.lower(): return 'pharmacy_unavailable'
    if 'restriction' in reason: return 'coverage_restriction'
    if 'Quantity' in reason: return 'quantity_limit'
    return 'requires_review'


def compare_profiles(profiles):
    """Run named development profiles independently; invalid input stays visible."""
    if not isinstance(profiles, dict):
        raise ValueError('Supply a mapping of profile names to intake records')
    results = {name: compare_plans(profile) for name, profile in profiles.items()}
    summary = []
    for name, result in results.items():
        counts = result.get('coverage_summary', {})
        summary.append({'profile': name, 'status': result['status'],
                        'plans_estimated': counts.get('plans_estimated', 0),
                        'plans_unavailable': counts.get('plans_unavailable', 0),
                        'input_errors': result.get('errors', [])})
    return {'purpose': 'Development checks, not held-out evaluation',
            'summary': summary, 'results': results}


def json_default(value):
    if isinstance(value, Decimal): return str(value)
    raise TypeError(type(value).__name__)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=ROOT/'evidence/integrated_intake_example.json')
    parser.add_argument('--output', type=Path, default=ROOT/'evidence/cost_engine_example.json')
    args = parser.parse_args()
    result = compare_plans(json.loads(args.profile.read_text()))
    args.output.write_text(json.dumps(result, indent=2, default=json_default))
    for p in result['plans']:
        print(p['contract_id'], p['plan_id'], p['plan_name'], p['status'], p.get('annual_total'), p['unavailable_reasons'])
    if result.get('errors'): print(result['errors'])
