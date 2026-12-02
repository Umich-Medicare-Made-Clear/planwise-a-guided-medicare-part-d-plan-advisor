import streamlit as st
from utils.drug_cache import init_db, search_drugs_cached, get_strengths_for_drug_cached

# Initialize database on first load
if "db_initialized" not in st.session_state:
    init_db()
    st.session_state.db_initialized = True

st.title("Your medications")
st.write(
    "Tell us about the prescription medications you currently take. "
    "This helps us estimate your prescription costs under different plans."
)

st.divider()

# Initialize medication list
if "medications" not in st.session_state:
    st.session_state.medications = []

if "no_medications" not in st.session_state:
    st.session_state.no_medications = False

if "drug_search_query" not in st.session_state:
    st.session_state.drug_search_query = ""

if "selected_drug_info" not in st.session_state:
    st.session_state.selected_drug_info = None

if "available_strengths" not in st.session_state:
    st.session_state.available_strengths = []


# No medications option
no_medications = st.checkbox(
    "I don't currently take any prescription medications.",
    key="no_medications"
)

if no_medications:
    st.info("No problem! You can continue without adding medications.")

else:
    # Side-by-side layout
    entry_col, list_col = st.columns([1, 1.3], gap="large")

    # LEFT: Medication entry form
    with entry_col:
        st.subheader("Add a medication")

        with st.form("medication_form", clear_on_submit=True):

            # Drug search with autocomplete
            drug_search = st.text_input(
                "Search for a medication",
                placeholder="e.g., Lisinopril or Lipitor",
                help="Start typing to see medication suggestions",
                key="drug_search_input"
            )
            
            # Show suggestions if user has typed something
            selected_drug = None
            selected_drug_rxcui = None
            
            if drug_search and len(drug_search) >= 2:
                # Use cached search to avoid repeated API calls
                search_results = search_drugs_cached(drug_search, limit=5)
                
                if search_results:
                    st.caption("💊 Available medications:")
                    
                    # Create display strings for suggestions
                    suggestions = {}
                    for drug in search_results:
                        display_text = f"{drug['generic_name']}"
                        if drug['brand_name']:
                            display_text += f" ({drug['brand_name']})"
                        # Add strength info if available
                        if drug.get('strength'):
                            display_text += f" - {drug['strength']}"
                        suggestions[display_text] = drug
                    
                    # Store suggestions in session for selectbox
                    st.session_state.drug_suggestions = suggestions
                    
                    if suggestions:
                        selected_option = st.selectbox(
                            "Select medication:",
                            options=list(suggestions.keys()),
                            key="drug_selectbox"
                        )
                        selected_drug = suggestions.get(selected_option)
                        selected_drug_rxcui = selected_drug.get("rxcui") if selected_drug else None
                        
                        # Fetch available strengths for this drug
                        if selected_drug_rxcui:
                            available_strengths = get_strengths_for_drug_cached(selected_drug_rxcui)
                            st.session_state.available_strengths = available_strengths
                            
                            if available_strengths:
                                st.caption(f"📋 Found {len(available_strengths)} dosage option(s) for this medication")
            
            # Populate form with selected drug info
            if selected_drug:
                medication_name = selected_drug["generic_name"]
                default_strength = selected_drug.get("strength", "")
                drug_form = selected_drug.get("form", "")
            else:
                medication_name = drug_search
                default_strength = ""
                drug_form = ""

            # Dosage dropdown with available options or text input fallback
            st.write("**Strength / dosage:**")
            
            if st.session_state.available_strengths:
                # Create options for selectbox
                strength_options = []
                for s in st.session_state.available_strengths:
                    display = f"{s['strength']}"
                    if s['form']:
                        display += f" ({s['form']})"
                    strength_options.append(display)
                
                dosage = st.selectbox(
                    "Select available strength:",
                    options=strength_options,
                    key="dosage_selectbox",
                    help="Choose from available dosage options for this medication"
                )
            else:
                # Fallback to text input if no strengths found
                dosage = st.text_input(
                    "Enter strength or dosage",
                    placeholder="e.g., 10 mg",
                    value=default_strength,
                    help="Automatically populated from RxNorm database if available"
                )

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
                if not medication_name.strip():
                    st.error("Please enter a medication name.")
                elif not dosage.strip():
                    st.error("Please enter the medication strength or dosage.")
                else:
                    st.session_state.medications.append({
                        "name": medication_name.strip(),
                        "dosage": dosage.strip(),
                        "frequency": frequency,
                        "quantity": quantity,
                        "quantity_unit": quantity_unit,
                        "days_supply": days_supply
                    })
                    # Reset form state
                    st.session_state.available_strengths = []
                    st.rerun()

    # RIGHT: Medication list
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

        else:
            st.info("Your added medications will appear here.")


# Navigation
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
