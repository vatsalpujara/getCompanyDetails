# FuelON Bharat — Autonomous Company Research & Qualification Agent

An interactive Streamlit application powered by live web search and LLM synthesis to research, qualify, and prepare tailored outreach briefs for B2B, B2C, and hybrid companies.

## Key Features

* **B2B / B2C / Both Classification:** Identifies a company's business model along with supporting evidence and source attribution.
* **Company Profile & Intelligence:** Summarizes what the company does, approximate size, key locations, recent news, competitors, and decision-makers/contacts.
* **Confidence & Source Grounding:** Displays source URLs and confidence tags (`Verified`, `Inferred`, `Not found`) across facts, with inferred domain logos clearly labeled as unverified.
* **Tailored Meeting Prep:** Generates discovery questions and likely sales objections paired with suggested responses.
* **Batch CSV Processing:** Upload a CSV file (up to 5 companies, with or without a header row) to generate briefs in batch.
* **Multi-Format Exports & History:** Export individual briefs as **JSON**, **CSV**, or color-styled **PDF**, and revisit past lookups in **Saved History** with smooth scroll navigation.
* **WhatsApp Cloud API & Webhook Simulator:** Format briefs for WhatsApp and dispatch messages via Meta's WhatsApp Cloud API when configured, or run in simulator mode when credentials are not set.

## Project Structure

```text
fuelon-agent/
├── app.py              # Streamlit UI, exports (PDF/CSV/JSON), history, and WhatsApp simulator
├── agent.py            # Research, web search, and qualification brief generation logic
├── requirements.txt    # Python dependencies
├── .gitignore          # Ignored files and local secrets/history
├── LICENSE             # Repository license
└── README.md           # Project documentation
```

## Setup & Local Run

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment variables**

   Create a `.env` file (or `.streamlit/secrets.toml`) with your API keys:

   ```env
   GEMINI_API_KEY=your_gemini_api_key
   TAVILY_API_KEY=your_tavily_api_key
   # Optional: only needed for live Meta WhatsApp Cloud API dispatch
   WHATSAPP_TOKEN=your_whatsapp_token
   WHATSAPP_PHONE_ID=your_whatsapp_phone_id
   ```

3. **Start the app**

   ```bash
   streamlit run app.py
   ```

## Deployment Notes

* Keep `.env`, `.streamlit/secrets.toml`, and `history.json` out of version control (already included in `.gitignore`).
* On Streamlit Community Cloud, set `GEMINI_API_KEY` and `TAVILY_API_KEY` inside **App settings -> Secrets**.
