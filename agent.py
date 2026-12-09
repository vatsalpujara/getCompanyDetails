import json
import os
from typing import List, Literal
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from tavily import TavilyClient
from urllib.parse import urlparse

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

tavily_client = TavilyClient(api_key=TAVILY_API_KEY)
genai_client = genai.Client(api_key=GEMINI_API_KEY)


class Fact(BaseModel):
    value: str = Field(description="Extracted fact, or 'Not found' if unavailable in sources")
    source_url: str = Field(description="Exact URL from the search results, or empty string if Not found")
    confidence: Literal["Verified", "Inferred", "Not found"]


class Classification(BaseModel):
    model: Literal["B2B", "B2C", "Both", "Not found"]
    evidence: Fact


class Profile(BaseModel):
    summary: Fact
    size: Fact
    locations: Fact
    recent_news: Fact


class ObjectionItem(BaseModel):
    objection: str
    response: str


class MeetingPrep(BaseModel):
    discovery_questions: List[str] = Field(description="3 tailored discovery questions")
    objections: List[ObjectionItem] = Field(description="2 likely objections with responses")


class CompanyBrief(BaseModel):
    company_name: str
    classification: Classification
    profile: Profile
    competitors: List[Fact] = Field(description="2 to 3 key competitors")
    decision_makers: List[Fact] = Field(description="Publicly listed decision-makers or contacts")
    meeting_prep: MeetingPrep


def search_web(query: str) -> list[dict]:
    res = tavily_client.search(query=query, search_depth="basic", max_results=4)
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "content": r.get("content", ""),
        }
        for r in res.get("results", [])
    ]


def research_company(company_name: str) -> dict:
    overview = search_web(f"{company_name} company pricing business model B2B B2C")
    size_search = search_web(f"{company_name} employees headcount workforce size")
    locations_search = search_web(f"{company_name} headquarters office location address")
    leadership = search_web(f"{company_name} CEO founder leadership team")
    competitors_news = search_web(f"{company_name} competitors news 2025 2026")

    context = json.dumps(
        {
            "overview": overview,
            "size_search": size_search,
            "locations_search": locations_search,
            "leadership": leadership,
            "competitors_and_news": competitors_news,
        },
        ensure_ascii=False,
    )

    prompt = f"""
You are an Autonomous Company Research & Qualification Agent.
Analyze ONLY the provided web search results for "{company_name}" and return structured JSON matching the schema.

STRICT HALLUCINATION & CONFIDENCE RULES:
- Every fact MUST cite an exact "source_url" from the provided search context.
- Never invent contacts, numbers, headcount, addresses, or URLs.
- For profile.size, check size_search and overview carefully for employee count, headcount, or team size. If no headcount number is present in any snippet, set value to "Not found", source_url to "", and confidence to "Not found".
- Use confidence = "Verified" ONLY when the fact is directly and explicitly stated in a snippet from the search context.
- Use confidence = "Inferred" when the fact is synthesized, combined, or reasonably deduced from the search snippets (for example, inferring B2B/B2C/Both from product/pricing descriptions or combining city/country mentions from snippets) while still anchored to a real source_url in the context.
- Use confidence = "Not found" (with value = "Not found" and source_url = "") ONLY when the search context has no credible information on that field.
- Include 2-3 competitors, 3 tailored discovery questions, and 2 objections with responses.

Search Context:
{context}
"""

    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    last_error = None
    response = None

    for model_name in models_to_try:
        try:
            response = genai_client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=CompanyBrief,
                ),
            )
            break
        except Exception as e:
            last_error = e

    if response is None:
        raise last_error

    data = json.loads(response.text)
    data["company_name"] = company_name
    return data


if __name__ == "__main__":
    test_name = input("Enter a company name to test (e.g., Razorpay): ").strip() or "Razorpay"
    brief = research_company(test_name)
    print(json.dumps(brief, indent=2, ensure_ascii=False))
