import streamlit as st
import pandas as pd
import json
import plotly.express as px
from groq import Groq

# ─── Page config ────────────────────────────────────────────────
st.set_page_config(
    page_title="SentiCo — Sentiment Analyzer",
    page_icon="🔷",
    layout="wide"
)

st.title("🔷 SentiCo — Customer Sentiment Analyzer")
st.caption("Built by Pablo Nguyen & Michael Joiner | Powered by Llama 3 (Groq) | Internal analyst tool")

# ─── Sidebar ────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Settings")
    api_key = st.text_input(
        "Groq API Key",
        type="password",
        help="Get your free key at console.groq.com"
    )
    business_name = st.text_input("Business Name", placeholder="e.g. Joe's Tacos")
    platform = st.selectbox(
        "Review Platform",
        ["Google Reviews", "Yelp", "DoorDash", "Uber Eats", "Grubhub", "Instagram", "YouTube", "Other"]
    )
    
    st.divider()
    st.caption("🔒 Powered by Llama 3 via Groq — open source model")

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
                
                if isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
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

# ─── Preview ─────────────────────────────────────────────────────
if reviews:
    with st.expander(f"👀 Preview first 5 of {len(reviews)} reviews"):
        for i, r in enumerate(reviews[:5]):
            st.write(f"**{i+1}.** {r['text'][:200]}")
            st.caption(f"Rating: {r['rating']} | Date: {r['date']}")

# ─── Analyze ─────────────────────────────────────────────────────
st.subheader("Step 2: Analyze")

# Review count warning
if reviews:
    total_in_file = len(reviews)
    blank_count = sum(1 for r in reviews if not r["text"].strip())
    usable = total_in_file - blank_count
    capped = min(usable, 500)

    st.info(
        f"📋 **File stats:** {total_in_file} total entries | "
        f"{blank_count} blank/skipped | "
        f"{usable} usable reviews | "
        f"**{capped} will be analyzed**"
    )

analyze_btn = st.button(
    "🔍 Run Sentiment Analysis",
    disabled=not (reviews and api_key)
)

if analyze_btn:
    if not api_key:
        st.error("Please add your Groq API key in the sidebar.")
    elif not reviews:
        st.error("Please load some reviews first.")
    else:
        # Cap at 110 reviews to avoid token limits
        reviews_to_analyze = reviews[:110]
        
        with st.spinner("Analyzing with Llama 3... usually takes 5–15 seconds ⚡"):
            
            review_block = "\n\n".join(
                [f"Review {i+1} (Rating: {r['rating']}, Date: {r['date']}):\n{r['text']}"
                 for i, r in enumerate(reviews_to_analyze)]
            )
            
            prompt = f"""You are a senior customer sentiment analyst. Analyze these {len(reviews_to_analyze)} reviews for {business_name or 'this business'} on {platform}. Be specific, quote directly, name exact items/staff behaviors. Flag any complaint appearing 3+ times as priority.

REVIEWS:
{review_block}

Respond with ONLY these sections in order:

## HEALTH SCORECARD
- Score: [X.X/10] | Positive: [%] | Neutral: [%] | Negative: [%]
- Promoter Proxy: [% recommend language] vs [% warn-away language]
- Velocity: [Increasing/Stable/Declining/Unknown] — one sentence
- Risk: [🟢 GREEN / 🟡 YELLOW / 🔴 RED] — one sentence

## EXECUTIVE SUMMARY
3 sentences: overall experience, biggest strength, most urgent problem.

## TOP PRAISE THEMES
Top 3-5 only. Each: theme name — specific explanation — one direct quote.

## TOP COMPLAINT CLUSTERS
Top 3-5 only. Each: complaint name — frequency — severity [Low/Med/High] — one direct quote.

## OPERATIONAL DAMAGE REPORT
Top 3 only. Each on one line:
[Problem] | [quote] | [Low/Med/High] | [Staff/Kitchen/Platform/Facility/Management] | [fix]

## COMPETITIVE SIGNAL
- Competitors named: [list or "none detected"]
- Comparison language: [examples or "none detected"]
- Platform friction: [delivery vs dine-in complaints or "none detected"]

## NOTABLE KEYWORDS
- Positive: [8-10 words]
- Negative: [5-8 words]

## TIMING PATTERNS
Note date spikes, weekend vs weekday clusters, improving or declining trend. If dates unknown, say so in one sentence.

## RECOMMENDED ACTIONS
[URGENT — 7 days] Title: what, why, how.
[SHORT-TERM — 30 days] Title: what, why, how.
[STRATEGIC — 60-90 days] Title: what, why, how.
[QUICK WIN] Title: what, why, how."""
            
            try:
                client = Groq(api_key=api_key)
                
                response = client.chat.completions.create(
                    model="llama-3.3-70b-versatile",
                    messages=[
                        {
                            "role": "system",
                            "content": "You are a senior customer sentiment analyst. Be specific, direct, and quote evidence from reviews."                        },
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],
                    temperature=0.3,
                    max_tokens=4000,
                )
                
                analysis = response.choices[0].message.content
                
                st.session_state["analysis"] = analysis
                st.session_state["review_count"] = len(reviews_to_analyze)
                st.session_state["business"] = business_name or "Business"
                st.session_state["platform"] = platform
                
            except Exception as e:
                st.error(f"Groq API error: {e}")
                st.info("Double-check your API key at console.groq.com")

# ─── Results ─────────────────────────────────────────────────────
if "analysis" in st.session_state:
    st.divider()
    
    # Header row
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("Business", st.session_state["business"])
    with col2:
        st.metric("Reviews Analyzed", st.session_state["review_count"])
    with col3:
        st.metric("Platform", st.session_state["platform"])
    
    st.divider()
    st.subheader("📋 Sentiment Report")
    st.markdown(st.session_state["analysis"])
    
    # ─── Export ──────────────────────────────────────────────────
    st.divider()
    st.subheader("Step 3: Export Report")
    
    export_content = f"""# SentiCo Sentiment Report

**Business:** {st.session_state['business']}
**Platform:** {st.session_state['platform']}
**Reviews Analyzed:** {st.session_state['review_count']}
**Model:** Llama 3 70B via Groq

---

{st.session_state['analysis']}

---
*Report generated by SentiCo | Built by Pablo Nguyen & Michael Joiner*
*Powered by Llama 3 (open-source) via Groq inference*
"""
    
    st.download_button(
        label="⬇️ Download Report (.md)",
        data=export_content,
        file_name=f"sentico_{st.session_state['business'].replace(' ', '_')}_report.md",
        mime="text/markdown"
    )

elif not reviews:
    st.info("👆 Upload a file or paste reviews above to get started.")

if not api_key:
    st.sidebar.warning("⚠️ Add your Groq API key to run analysis.")
    st.sidebar.markdown("[Get free key →](https://console.groq.com)")
