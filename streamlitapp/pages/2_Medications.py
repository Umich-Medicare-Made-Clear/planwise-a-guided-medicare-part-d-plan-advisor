import streamlit as st
from utils.drug_cache import search_drugs_cached, get_strengths_for_drug_cached
from utils.drug_database import init_db

if "db_initialized" not in st.session_state:
    init_db()
    st.session_state.db_initialized = True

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

if "search_query_input" not in st.session_state:
    st.session_state.search_query_input = ""

if "selected_drug_info" not in st.session_state:
    st.session_state.selected_drug_info = None

if "available_strengths" not in st.session_state:
    st.session_state.available_strengths = []

if "search_results" not in st.session_state:
    st.session_state.search_results = []


def on_search_change():
    """Called whenever the search input changes"""
    query = st.session_state.search_query_input
    
    if query and len(query.strip()) >= 2:
        results = search_drugs_cached(query, limit=10)
        st.session_state.search_results = results
    else:
        st.session_state.search_results = []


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

        st.text_input(
            "Search for a medication",
            placeholder="e.g., Lisinopril or Lipitor",
            help="Start typing to see medication suggestions",
            key="search_query_input",
            on_change=on_search_change
        )
        
        if st.session_state.search_query_input:
            st.caption(f"🔍 Searching for: '{st.session_state.search_query_input}'")
        
        selected_drug = None
        selected_drug_rxcui = None
        selected_strength_obj = None
        
        if st.session_state.search_results:
            st.caption(f"✅ Found {len(st.session_state.search_results)} medication(s)")
            
            if len(st.session_state.search_results) > 0:
                st.caption("💊 Select a medication:")
                
                med_names = [drug['generic_name'] for drug in st.session_state.search_results]
                selected_option = st.selectbox(
                    "Available medications:",
                    options=med_names,
                    key="drug_selectbox",
                    label_visibility="collapsed"
                )
                
                selected_drug = next((drug for drug in st.session_state.search_results if drug['generic_name'] == selected_option), None)
                selected_drug_rxcui = selected_drug.get("rxcui") if selected_drug else None
                
                if selected_drug_rxcui:
                    with st.spinner("Loading dosage options..."):
                        available_strengths = get_strengths_for_drug_cached(selected_drug_rxcui)
                        st.session_state.available_strengths = available_strengths
                    
                    if available_strengths:
                        st.caption(f"📋 Select dosage ({len(available_strengths)} option(s)):")
                        
                        # Debug: Show what was fetched
                        st.write("DEBUG: Available strengths data:")
                        for i, s in enumerate(available_strengths):
                            st.write(f"  {i}: name={s.get('name')}, rxcui={s.get('rxcui')}, ndc={s.get('ndc')}")
                        
                        strength_displays = []
                        for s in available_strengths:
                            display = f"{s['strength']}"
                            if s.get('form'):
                                display += f" ({s['form']})"
                            if s.get('ndc'):
                                display += f" [NDC: {s['ndc']}]"
                            else:
                                display += " [NDC: fetching...]"
                            strength_displays.append(display)
                        
                        selected_strength_display = st.selectbox(
                            "Available dosages:",
                            options=strength_displays,
                            key="strength_selectbox",
                            label_visibility="collapsed"
                        )
                        
                        idx = strength_displays.index(selected_strength_display)
                        selected_strength_obj = available_strengths[idx]
                    else:
                        st.warning("No dosages found for this medication.")
        elif st.session_state.search_query_input and len(st.session_state.search_query_input.strip()) >= 2:
            st.warning("❌ No medications found. Try a different search term.")

        if selected_drug:
            medication_name = selected_drug["generic_name"]
            if selected_strength_obj:
                default_strength = selected_strength_obj.get("strength", "")
            else:
                default_strength = ""
        else:
            medication_name = ""
            default_strength = ""

        # Only show the form if both medication and strength are selected
        if selected_drug and selected_strength_obj:
            with st.form("medication_form", clear_on_submit=True):
                st.subheader("Prescription details")

                dosage = selected_strength_obj.get("strength", "")
                st.info(f"💊 **Dosage:** {dosage}")

                frequency = st.selectbox(
                    "How often do you take it?",
                    [
                        "Once daily",
                        "Twice daily",
                        "Three times daily",
                        "Four times daily",
                        "As needed",
                        "Other"
                    ]
                )

                quantity = st.number_input(
                    "Quantity per refill",
                    min_value=0,
                    step=1,
                    value=30
                )

                quantity_unit = st.selectbox(
                    "Quantity unit",
                    ["tablets", "capsules", "mL", "inhalers", "patches", "other"]
                )

                days_supply = st.selectbox(
                    "How many days does each refill typically last?",
                    ["30 days", "60 days", "90 days", "Other"]
                )

                submitted = st.form_submit_button(
                    "Add medication",
                    use_container_width=True
                )

                if submitted:
                    med_dict = {
                        "name": medication_name.strip(),
                        "dosage": dosage.strip(),
                        "frequency": frequency,
                        "quantity": quantity,
                        "quantity_unit": quantity_unit,
                        "days_supply": days_supply
                    }
                    
                    if selected_drug:
                        med_dict["rxcui"] = selected_drug.get("rxcui", "")
                    
                    if selected_strength_obj:
                        med_dict["rxcui"] = selected_strength_obj.get("rxcui", "")
                        med_dict["ndc"] = selected_strength_obj.get("ndc", "")
                    
                    st.session_state.medications.append(med_dict)
                    st.session_state.available_strengths = []
                    st.session_state.search_results = []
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

                    quantity_display = (
                        f"{med['quantity']} {med['quantity_unit']}"
                        if med.get("quantity")
                        else "Quantity not provided"
                    )

                    st.caption(f"{med['dosage']} · {med['frequency']}")
                    st.caption(f"{quantity_display} · {med['days_supply']}")
                    
                    if med.get("rxcui") or med.get("ndc"):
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
