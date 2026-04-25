"""
Run this directly: python test_groq_standalone.py
Flask context ki zaroorat nahi - pure Groq API test
"""

from groq import Groq
import json
import re

# ─── CONFIG ───────────────────────────────────────────────

# ─── HELPER ───────────────────────────────────────────────
def strip_json_fences(text: str) -> str:
    text = re.sub(r'^```(?:json)?\s*', '', text.strip(), flags=re.IGNORECASE)
    text = re.sub(r'\s*```$', '', text.strip())
    return text.strip()

# ─── TEST 1: Basic connectivity ───────────────────────────
def test_basic_connectivity():
    print("\n" + "="*50)
    print("TEST 1: Basic Groq API connectivity")
    print("="*50)
    try:
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[{"role": "user", "content": "Say only: hello"}],
            max_tokens=20
        )
        result = resp.choices[0].message.content.strip()
        print(f"✅ API connected! Response: {result}")
        return True
    except Exception as e:
        print(f"❌ API connection FAILED: {e}")
        return False

# ─── TEST 2: JSON generation ──────────────────────────────
def test_json_generation():
    print("\n" + "="*50)
    print("TEST 2: JSON question generation")
    print("="*50)
    try:
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert technical recruiter. You MUST return ONLY a valid JSON array. No explanation, no markdown, no code fences. Just the raw JSON array."
                },
                {
                    "role": "user",
                    "content": """Generate exactly 3 interview questions for the role: python developer

Return ONLY this JSON array, nothing else:
[
  {
    "question": "your question here",
    "ideal": "ideal answer here",
    "topic": "topic name",
    "difficulty": "easy"
  }
]

Mix difficulties: easy, medium, hard."""
                }
            ],
            max_tokens=2000,
            temperature=0.7
        )
        raw = resp.choices[0].message.content.strip()

        print(f"\n📦 RAW RESPONSE (first 500 chars):\n{raw[:500]}")

        # Clean and parse
        cleaned = strip_json_fences(raw)
        match = re.search(r'\[.*\]', cleaned, re.DOTALL)

        if match:
            questions = json.loads(match.group(0))
            print(f"\n✅ PARSED OK! Got {len(questions)} questions:")
            for i, q in enumerate(questions, 1):
                print(f"\n  Q{i}: {q.get('question', 'N/A')}")
                print(f"  Ideal: {q.get('ideal', 'N/A')[:80]}...")
                print(f"  Difficulty: {q.get('difficulty', 'N/A')}")
            return True
        else:
            print("\n❌ FAILED: No JSON array found in response")
            print(f"Cleaned text: {cleaned[:300]}")
            return False

    except json.JSONDecodeError as e:
        print(f"❌ JSON parse error: {e}")
        print(f"Cleaned text was: {cleaned[:300]}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

# ─── TEST 3: Evaluation JSON ──────────────────────────────
def test_evaluation():
    print("\n" + "="*50)
    print("TEST 3: Answer evaluation JSON")
    print("="*50)
    try:
        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "You are a senior interviewer. Return ONLY a valid JSON object. No markdown, no explanation."
                },
                {
                    "role": "user",
                    "content": """Evaluate this interview answer.

Role: python developer
Question: What is a Python decorator?
Candidate Answer: A decorator is a function that wraps another function to add extra behavior.

Return ONLY this JSON:
{
  "score": 7,
  "technical_score": 7,
  "communication_score": 8,
  "feedback": "2-3 sentence feedback here",
  "weak_topics": ["topic1"],
  "follow_up": "one follow-up question here"
}"""
                }
            ],
            max_tokens=500,
            temperature=0.7
        )
        raw = resp.choices[0].message.content.strip()
        print(f"\n📦 RAW RESPONSE:\n{raw[:400]}")

        cleaned = strip_json_fences(raw)
        match = re.search(r'\{.*\}', cleaned, re.DOTALL)

        if match:
            result = json.loads(match.group(0))
            print(f"\n✅ PARSED OK!")
            print(f"  Score: {result.get('score')}/10")
            print(f"  Feedback: {result.get('feedback')}")
            print(f"  Follow-up: {result.get('follow_up')}")
            return True
        else:
            print("\n❌ No JSON object found")
            return False

    except Exception as e:
        print(f"❌ Error: {e}")
        return False


# ─── MAIN ─────────────────────────────────────────────────
if __name__ == "__main__":
    print("🚀 Starting Groq API Tests...\n")

    t1 = test_basic_connectivity()
    if not t1:
        print("\n⛔ Stopping - API not reachable. Check your API key and internet connection.")
        exit(1)

    t2 = test_json_generation()
    t3 = test_evaluation()

    print("\n" + "="*50)
    print("RESULTS:")
    print(f"  Test 1 (Connectivity):   {'✅ PASS' if t1 else '❌ FAIL'}")
    print(f"  Test 2 (JSON Questions): {'✅ PASS' if t2 else '❌ FAIL'}")
    print(f"  Test 3 (Evaluation):     {'✅ PASS' if t3 else '❌ FAIL'}")
    print("="*50)

    if t2 and t3:
        print("\n✅ All good! Now replace your app.py functions with the fixed versions below.")
    else:
        print("\n⚠️  JSON parsing issues detected. See output above for details.")