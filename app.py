import streamlit as st
import anthropic
import pandas as pd
import json
import plotly.express as px

# ─── Page config ────────────────────────────────────────────────
st.set_page_config(
    page_title="SentiCo — Sentiment Analyzer",
    page_icon="📊",
    layout="wide"
)

st.title("📊 SentiCo — Customer Sentiment Analyzer")
st.caption("Built by Pablo | Internal analyst tool")

# ─── Sidebar: API key input ──────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Settings")
    api_key = st.text_input(
        "Anthropic API Key",
        type="password",
        help="Get your key at console.anthropic.com"
    )
    business_name = st.text_input("Business Name", placeholder="e.g. Joe's Tacos")
    platform = st.selectbox(
        "Review Platform",
        ["Google Reviews", "Yelp", "DoorDash", "Uber Eats", "Instagram", "YouTube", "Other"]
    )

# ─── Input methods ───────────────────────────────────────────────
st.subheader("Step 1: Load Reviews")

input_method = st.radio(
    "How do you want to add reviews?",
    ["📁 Upload JSON file (from Outscraper/Apify)", "✏️ Paste reviews manually"]
)

reviews = []

if input_method == "📁 Upload JSON file (from Outscraper/Apify)":
    uploaded_file = st.file_uploader("Upload your JSON file", type=["json", "csv"])
    
    if uploaded_file:
        try:
            if uploaded_file.name.endswith(".json"):
                data = json.load(uploaded_file)
                
                # Handle both list-of-dicts and nested formats
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
                            # Try common field names from Outscraper/Apify
                            text = (
                                item.get("review_text") or
                                item.get("text") or
                                item.get("snippet") or
                                item.get("body") or
                                ""
                            )
                            if text and text.strip():
                                reviews.append({
                                    "text": text.strip(),
                                    "rating": item.get("review_rating") or item.get("rating") or item.get("stars") or "N/A",
                                    "date": item.get("review_datetime_utc") or item.get("date") or "Unknown"
                                })
                
            elif uploaded_file.name.endswith(".csv"):
                df = pd.read_csv(uploaded_file)
                # Auto-detect the review column
                text_col = None
                for col in ["review_text", "text", "snippet", "body", "comment", "review"]:
                    if col in df.columns:
                        text_col = col
                        break
                
                if text_col:
                    for _, row in df.iterrows():
                        if pd.notna(row[text_col]) and str(row[text_col]).strip():
                            reviews.append({
                                "text": str(row[text_col]).strip(),
                                "rating": row.get("review_rating") or row.get("rating") or "N/A",
                                "date": row.get("review_datetime_utc") or row.get("date") or "Unknown"
                            })
                else:
                    st.warning("Could not find a review text column. Make sure your CSV has a column named 'review_text', 'text', or 'comment'.")
            
            if reviews:
                st.success(f"✅ Loaded {len(reviews)} reviews from file.")
        
        except Exception as e:
            st.error(f"Could not read file: {e}")

else:
    pasted_text = st.text_area(
        "Paste reviews here — one per line",
        height=200,
        placeholder="The tacos were amazing!\nService was slow but food made up for it.\nBest enchiladas in town."
    )
    if pasted_text.strip():
        for line in pasted_text.strip().split("\n"):
            if line.strip():
                reviews.append({"text": line.strip(), "rating": "N/A", "date": "Unknown"})
        st.success(f"✅ Loaded {len(reviews)} reviews from paste.")

# ─── Show preview ────────────────────────────────────────────────
if reviews:
    with st.expander(f"Preview first 5 of {len(reviews)} reviews"):
        for i, r in enumerate(reviews[:5]):
            st.write(f"**{i+1}.** {r['text'][:200]}...")
            st.caption(f"Rating: {r['rating']} | Date: {r['date']}")

# ─── Analyze button ───────────────────────────────────────────────
st.subheader("Step 2: Analyze")

if st.button("🔍 Run Sentiment Analysis", disabled=not (reviews and api_key)):
    if not api_key:
        st.error("Please add your Anthropic API key in the sidebar.")
    elif not reviews:
        st.error("Please load some reviews first.")
    else:
        with st.spinner("Analyzing reviews with Claude... this takes 10–30 seconds."):
            
            # Build the reviews text block
            review_block = "\n\n".join(
                [f"Review {i+1} (Rating: {r['rating']}, Date: {r['date']}):\n{r['text']}"
                 for i, r in enumerate(reviews)]
            )
            
            prompt = f"""You are a professional customer sentiment analyst. 
Analyze the following {len(reviews)} customer reviews for {business_name or 'this business'} from {platform}.

REVIEWS:
{review_block}

Return your analysis in this EXACT format with these section headers:

## EXECUTIVE SUMMARY
2-3 sentences summarizing the overall customer experience.

## SENTIMENT BREAKDOWN
- Overall Sentiment: [Positive / Mixed / Negative] with a score like 7.2/10
- Positive reviews: [approximate %]
- Neutral reviews: [approximate %]  
- Negative reviews: [approximate %]

## TOP PRAISE THEMES
List the top 3-5 things customers love most, with example phrases.

## TOP COMPLAINT CLUSTERS
List the top 3-5 recurring complaints, with example phrases.

## NOTABLE KEYWORDS
List 10-15 words or short phrases that appear frequently.

## TIMING PATTERNS
Note any patterns you can detect in dates or review frequency. If dates are unknown, say so.

## RECOMMENDED ACTIONS
Give 3-5 specific, actionable recommendations the business should take based on these reviews.

## CONFIDENCE NOTES
Note any limitations (small sample size, missing dates, etc.)
"""
            
            try:
                client = anthropic.Anthropic(api_key=api_key)
                message = client.messages.create(
                    model="claude-haiku-4-5-20251001",  # Cheapest Claude model
                    max_tokens=2000,
                    messages=[{"role": "user", "content": prompt}]
                )
                
                analysis = message.content[0].text
                
                # Store in session state so it doesn't disappear
                st.session_state["analysis"] = analysis
                st.session_state["review_count"] = len(reviews)
                st.session_state["business"] = business_name or "Business"
                
            except Exception as e:
                st.error(f"API error: {e}")
                st.info("Tip: Double-check your API key at console.anthropic.com")

# ─── Display results ──────────────────────────────────────────────
if "analysis" in st.session_state:
    st.divider()
    st.subheader(f"📋 Analysis Report — {st.session_state['business']}")
    st.caption(f"Based on {st.session_state['review_count']} reviews from {platform if 'platform' in dir() else 'unknown platform'}")
    
    # Display the full analysis
    st.markdown(st.session_state["analysis"])
    
    # Export button
    st.divider()
    st.subheader("Step 3: Export")
    
    export_content = f"""# SentiCo Sentiment Report
**Business:** {st.session_state['business']}
**Reviews Analyzed:** {st.session_state['review_count']}
**Platform:** {platform}

---

{st.session_state['analysis']}

---
*Report generated by SentiCo | Built by Pablo*
"""
    
    st.download_button(
        label="⬇️ Download Report as Markdown",
        data=export_content,
        file_name=f"sentico_report_{st.session_state['business'].replace(' ', '_')}.md",
        mime="text/markdown"
    )

elif not (reviews):
    st.info("👆 Upload a file or paste reviews above to get started.")

if not api_key:
    st.sidebar.warning("⚠️ Add your API key to run analysis.")
