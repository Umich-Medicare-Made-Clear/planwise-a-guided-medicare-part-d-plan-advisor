import streamlit as st
from utils.drug_cache import init_db, search_drugs_cached, get_strengths_for_drug_cached
import sys

# Enable debug printing
print("=" * 50, file=sys.stderr)
print("PAGE LOADED: 2_Medications.py", file=sys.stderr)
print("=" * 50, file=sys.stderr)

# Initialize database on first load
if "db_initialized" not in st.session_state:
    print("Initializing DB...", file=sys.stderr)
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

if "search_results" not in st.session_state:
    st.session_state.search_results = []


# Callback function to handle search when text changes
def on_search_change():
    """Called whenever the search input changes"""
    query = st.session_state.drug_search_query
    print(f"\n🔄 Search callback triggered! Query: '{query}'", file=sys.stderr)
    
    if query and len(query.strip()) >= 2:
        print(f"✅ Query is long enough ({len(query)} chars). Fetching results...", file=sys.stderr)
        results = search_drugs_cached(query, limit=5)
        st.session_state.search_results = results
        print(f"Got {len(results)} results", file=sys.stderr)
    else:
        print(f"⚠️ Query too short or empty", file=sys.stderr)
        st.session_state.search_results = []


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

        # SEARCH INPUT WITH CALLBACK - triggers on every keystroke
        st.text_input(
            "Search for a medication",
            placeholder="e.g., Lisinopril or Lipitor",
            help="Start typing to see medication suggestions",
            key="drug_search_query",
            on_change=on_search_change  # This calls the function when text changes!
        )
        
        # Debug: Show what was typed
        if st.session_state.drug_search_query:
            st.caption(f"🔍 Searching for: '{st.session_state.drug_search_query}'")
        
        # Show suggestions if we have search results
        selected_drug = None
        selected_drug_rxcui = None
        
        if st.session_state.search_results:
            st.caption(f"✅ Found {len(st.session_state.search_results)} medication(s)")
            
            # Create display strings for suggestions
            suggestions = {}
            for drug in st.session_state.search_results:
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
                st.caption("💊 Available medications:")
                selected_option = st.selectbox(
                    "Select medication:",
                    options=list(suggestions.keys()),
                    key="drug_selectbox"
                )
                selected_drug = suggestions.get(selected_option)
                selected_drug_rxcui = selected_drug.get("rxcui") if selected_drug else None
                
                print(f"User selected: {selected_option} (RXCUI: {selected_drug_rxcui})", file=sys.stderr)
                
                # Fetch available strengths for this drug
                if selected_drug_rxcui:
                    available_strengths = get_strengths_for_drug_cached(selected_drug_rxcui)
                    st.session_state.available_strengths = available_strengths
                    
                    if available_strengths:
                        st.caption(f"📋 Found {len(available_strengths)} dosage option(s) for this medication")
        elif st.session_state.drug_search_query and len(st.session_state.drug_search_query.strip()) >= 2:
            st.warning("❌ No medications found. Try a different search term.")

        # Populate form with selected drug info
        if selected_drug:
            medication_name = selected_drug["generic_name"]
            default_strength = selected_drug.get("strength", "")
            drug_form = selected_drug.get("form", "")
        else:
            medication_name = st.session_state.drug_search_query
            default_strength = ""
            drug_form = ""

        # NOW THE FORM - for structured input
        with st.form("medication_form", clear_on_submit=True):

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
                    st.session_state.search_results = []
                    st.session_state.drug_search_query = ""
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
