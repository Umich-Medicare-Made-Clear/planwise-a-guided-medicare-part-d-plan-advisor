# Made with assistance from GitHub Copilot/Claude Sonnet 5.5.
import streamlit as st
from utils.drug_search import all_drugs, drug_label, strengths_for
from utils.estimate import is_pill
from utils.settings import DEBUG

# pills a day for each answer, to fill in the number of pills per refill
PER_DAY = {"Once daily": 1, "Twice daily": 2, "Three times daily": 3, "Four times daily": 4, "As needed": None, "Other": None}

st.title("Your medications")
st.write(
    "Tell us about the prescription medications you currently take. "
    "This helps us estimate your prescription costs under different plans."
)

st.divider()

if "medications" not in st.session_state:
    st.session_state.medications = []

if "no_medications" not in st.session_state:
    st.session_state.no_medications = False

if "available_strengths" not in st.session_state:
    st.session_state.available_strengths = []


no_medications = st.checkbox(
    "I don't currently take any prescription medications.",
    key="no_medications"
)

if no_medications:
    st.info("No problem! You can continue without adding medications.")

else:
    entry_col, list_col = st.columns([1, 1.3], gap="large")

    with entry_col:
        st.subheader("Add a medication")

        st.caption("This list only has drugs that at least one of the 12 plans covers. If you can't find yours, "
                   "the plans probably don't cover it. You can still add it: check \"My drug isn't in the list\".")

        # drugs not on any plan's drug list. we can't price them, but they show up in the results
        not_listed = st.checkbox("My drug isn't in the list", key="drug_not_listed")
        if not_listed:
            picked = None
            unlisted_name = st.text_input("Drug name", placeholder="As it's written on your pill bottle", key="unlisted_name")
            unlisted_strength = st.text_input("Strength (optional)", placeholder="For example, 10 mg", key="unlisted_strength")
            st.caption("None of the 12 plans have this drug on their drug list, so we can't estimate what it would cost. "
                       "We'll list it in your results so you can ask about it.")
            if st.button("Add this drug", type="primary", use_container_width=True):
                if not unlisted_name.strip():
                    st.error("Please type the drug's name.")
                else:
                    st.session_state.medications.append(
                        {"name": unlisted_name.strip(), "dosage": unlisted_strength.strip(), "unlisted": True})
                    for key in ("drug_not_listed", "unlisted_name", "unlisted_strength"):
                        st.session_state.pop(key, None)
                    st.rerun()
        else:
            # searchable dropdown like the pharmacy one. typing filters the list, brand names included
            picked = st.selectbox(
                "Search for a medication",
                all_drugs(),
                index=None,
                format_func=drug_label,
                placeholder="Type a drug name, like Lisinopril or Lipitor",
                key="drug_selectbox",
            )
        selected_drug = picked["display_name"] if picked else None
        selected_strength_obj = None

        if selected_drug:
            available_strengths = strengths_for(selected_drug)
            st.session_state.available_strengths = available_strengths

            if available_strengths:
                strength_displays = []
                for s in available_strengths:
                    display = f"{s['strength']}"
                    if s.get('form'):
                        display += f" ({s['form']})"
                    strength_displays.append(display)

                selected_strength_display = st.selectbox(
                    f"Dosage ({len(available_strengths)} option(s))",
                    options=strength_displays,
                    key="strength_selectbox",
                )

                idx = strength_displays.index(selected_strength_display)
                selected_strength_obj = available_strengths[idx]
            else:
                st.warning("No dosages found for this medication.")

        if selected_drug:
            medication_name = selected_drug
            if selected_strength_obj:
                default_strength = selected_strength_obj.get("strength", "")
            else:
                default_strength = ""
        else:
            medication_name = ""
            default_strength = ""

        # Only show the details if both medication and strength are selected. not a form, so the
        # number of pills can be filled in from how often they take it as they answer
        if selected_drug and selected_strength_obj:
            st.subheader("Prescription details")

            dosage = selected_strength_obj.get("strength", "")
            form = selected_strength_obj.get("form", "")
            st.info(f"💊 **Dosage:** {dosage}")
            if not is_pill(form):
                st.warning(
                    f"We can't estimate the cost of this kind of drug ({form.lower()}) yet. "
                    "You can still add it, and we'll remind you to ask each plan what it costs."
                )

            frequency = st.selectbox("How often do you take it?", list(PER_DAY), key="med_frequency")

            # the cost estimate only works with these three
            days_supply = st.selectbox(
                "How many days does each refill typically last?",
                ["30 days", "60 days", "90 days"],
                key="med_days"
            )

            # pills are priced per pill. other forms aren't priced, so the unit is just for the list
            quantity_unit = "pills" if is_pill(form) else "units"
            per_day = PER_DAY[frequency]
            guess = per_day * int(days_supply.split()[0]) if per_day and is_pill(form) else (30 if is_pill(form) else 1)
            quantity = st.number_input(
                "How many pills do you get each refill?" if is_pill(form) else "How much do you get each refill?",
                min_value=1,
                step=1,
                value=guess,
                key=f"med_quantity_{frequency}_{days_supply}",  # new key, so the guess updates when they change the answers above
                help="It's on your pill bottle label, often as QTY."
            )
            if per_day and is_pill(form):
                st.caption(f"We filled this in from how often you take it ({per_day} a day for {days_supply}). "
                           "Check your pill bottle label and change it if it's different.")

            if st.button("Add medication", type="primary", use_container_width=True):
                med_dict = {
                    "name": medication_name.strip(),
                    "dosage": dosage.strip(),
                    "frequency": frequency,
                    "quantity": quantity,
                    "quantity_unit": quantity_unit,
                    "days_supply": days_supply
                }

                # ids from planwise.duckdb, the cost engine needs these
                med_dict["rxcui"] = selected_strength_obj["rxcui"]
                med_dict["ndc"] = selected_strength_obj["ndc"]
                med_dict["full_name"] = selected_strength_obj["full_name"]
                med_dict["form"] = form

                st.session_state.medications.append(med_dict)
                st.session_state.available_strengths = []
                # clear the dropdown and details for the next one
                for key in [k for k in st.session_state if k in ("drug_selectbox", "strength_selectbox") or str(k).startswith("med_")]:
                    del st.session_state[key]
                st.rerun()

    with list_col:
        st.subheader("Your medication list")

        if st.session_state.medications:
            count = len(st.session_state.medications)
            st.caption(f"{count} medication(s) added")

            for i, med in enumerate(st.session_state.medications):
                with st.container(border=True):

                    name_col, remove_col = st.columns([4, 1])

                    with name_col:
                        st.markdown(f"**{i + 1}. {med['name']}**")

                    with remove_col:
                        if st.button("Remove", key=f"remove_{i}"):
                            st.session_state.medications.pop(i)
                            st.rerun()

                    if med.get("unlisted"):
                        if med.get("dosage"):
                            st.caption(med["dosage"])
                        st.caption("⚠️ Not on any of the 12 plans' drug lists. It'll be in your results, but we can't estimate its cost.")
                        continue

                    quantity_display = (
                        f"{med['quantity']} {med['quantity_unit']}"
                        if med.get("quantity")
                        else "Quantity not provided"
                    )

                    st.caption(f"{med['dosage']} · {med['frequency']}")
                    st.caption(f"{quantity_display} · {med['days_supply']}")
                    
                    if DEBUG and (med.get("rxcui") or med.get("ndc")):
                        with st.expander("Drug identifiers", expanded=False):
                            if med.get("rxcui"):
                                st.caption(f"**RXCUI:** {med['rxcui']}")
                            if med.get("ndc"):
                                st.caption(f"**NDC:** {med['ndc']}")
                            if not med.get("ndc"):
                                st.caption("⚠️ NDC not available for this strength")

        else:
            st.info("Your added medications will appear here.")


st.divider()

back_col, continue_col = st.columns([1, 3])

with back_col:
    if st.button("Back"):
        st.switch_page("pages/1_About_You.py")

with continue_col:
    if st.button("Continue", use_container_width=True):

        if not st.session_state.medications and not st.session_state.no_medications:
            st.error(
                "Please add at least one medication or select the option "
                "indicating you don't take any."
            )
        else:
            st.switch_page("pages/3_Pharmacy.py")
