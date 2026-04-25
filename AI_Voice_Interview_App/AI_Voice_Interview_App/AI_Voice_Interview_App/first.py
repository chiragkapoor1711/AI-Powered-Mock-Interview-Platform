from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from groq import Groq
import json
import os
import re
import sys
import requests
import speech_recognition as sr
from gtts import gTTS
from pydub import AudioSegment
from pydub.utils import which
import hashlib

if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
if sys.stderr.encoding.lower() != 'utf-8':
    sys.stderr.reconfigure(encoding='utf-8')

app = Flask(__name__)


# ─────────────────────────────────────────────
# ffmpeg setup
# ─────────────────────────────────────────────
try:
    ffmpeg_path  = r"C:\Users\chira\Downloads\ffmpeg-7.1.1-essentials_build\ffmpeg-7.1.1-essentials_build\bin\ffmpeg.exe"
    ffprobe_path = r"C:\Users\chira\Downloads\ffmpeg-7.1.1-essentials_build\ffmpeg-7.1.1-essentials_build\bin\ffprobe.exe"
    if os.path.exists(ffmpeg_path) and os.path.exists(ffprobe_path):
        AudioSegment.converter = ffmpeg_path
        AudioSegment.ffprobe   = ffprobe_path
        os.environ["PATH"]    += os.pathsep + os.path.dirname(ffmpeg_path)
        print("✅ ffmpeg configured successfully")
    else:
        print("⚠️  Warning: ffmpeg paths not found.")
except Exception as e:
    print(f"⚠️  Warning: Error setting up ffmpeg: {e}")

USER_FILE = 'users.json'
os.makedirs('static', exist_ok=True)


# ─────────────────────────────────────────────
# JSON UTILITY
# ─────────────────────────────────────────────

def strip_json_fences(text: str) -> str:
    """
    Properly remove markdown code fences from LLM output.
    Uses regex instead of lstrip (which strips chars, not strings).
    """
    text = re.sub(r'^```(?:json)?\s*', '', text.strip(), flags=re.IGNORECASE)
    text = re.sub(r'\s*```$', '', text.strip())
    return text.strip()


def safe_parse_json_array(raw: str) -> list | None:
    """Extract and parse the first JSON array found in text."""
    cleaned = strip_json_fences(raw)
    match = re.search(r'\[.*\]', cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as e:
            print(f"❌ JSON array parse error: {e}")
    return None


def safe_parse_json_object(raw: str) -> dict | None:
    """Extract and parse the first JSON object found in text."""
    cleaned = strip_json_fences(raw)
    match = re.search(r'\{.*\}', cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as e:
            print(f"❌ JSON object parse error: {e}")
    return None


# ─────────────────────────────────────────────
# LLM HELPERS
# ─────────────────────────────────────────────

def call_groq(messages: list, system: str = "", max_tokens: int = 1000) -> str:
    try:
        api_messages = []
        if system:
            api_messages.append({"role": "system", "content": system})
        api_messages.extend(messages)

        resp = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=api_messages,
            max_tokens=max_tokens,
            temperature=0.7
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        raise RuntimeError(f"Groq API error: {e}")


def generate_questions(role: str) -> list[dict]:
    """
    Generate QUESTIONS_PER_INTERVIEW questions via Groq.
    Falls back to static questions only if API or parsing fails.
    """
    system = (
        "You are an expert technical recruiter conducting advanced-level job interviews. "
        "You MUST return ONLY a valid JSON array. "
        "No explanation, no markdown code fences, no text before or after. "
        "Just the raw JSON array starting with [ and ending with ]."
    )

    prompt = f"""Generate exactly {QUESTIONS_PER_INTERVIEW} interview questions for this role: {role}

Return ONLY this JSON array, nothing else before or after:
[
  {{
    "question": "your question here",
    "ideal": "ideal answer here",
    "topic": "topic name",
    "difficulty": "easy"
  }}
]

Rules:
- Mix difficulties: easy, medium, hard
- Cover different areas relevant to {role} (e.g. DSA, System Design, practical skills, behavioral)
- Keep questions clear and specific to {role}
- No repeated questions"""

    try:
        raw = call_groq([{"role": "user", "content": prompt}], system=system, max_tokens=2000)
        print(f"\n🔍 RAW question response (first 400 chars):\n{raw[:400]}\n")

        questions = safe_parse_json_array(raw)

        if questions and isinstance(questions, list) and len(questions) > 0:
            # Validate each question has required keys
            valid = [q for q in questions if isinstance(q, dict) and "question" in q]
            if valid:
                print(f"✅ Generated {len(valid)} LLM questions for role: {role}")
                return valid[:QUESTIONS_PER_INTERVIEW]
            else:
                print("❌ Questions parsed but missing 'question' key")
        else:
            print(f"❌ Could not parse JSON array from response")

    except RuntimeError as e:
        print(f"❌ Groq API call failed: {e}")
    except Exception as e:
        print(f"❌ Unexpected error in generate_questions: {e}")

    # ── Fallback ─────────────────────────────────────────
    print("⚠️  Using fallback questions")
    return [
        {"question": f"Tell me about your experience with {role}.", "ideal": "Structured overview of relevant experience.", "topic": "General", "difficulty": "easy"},
        {"question": f"What is the most complex {role} problem you have solved?", "ideal": "Use STAR method with technical depth.", "topic": "Problem Solving", "difficulty": "medium"},
        {"question": "Explain a system design or architecture decision you made.", "ideal": "Discuss architecture, trade-offs, and scalability.", "topic": "System Design", "difficulty": "hard"},
        {"question": "How do you handle a situation where you disagree with your team?", "ideal": "Communication, empathy, data-driven resolution.", "topic": "Behavioral", "difficulty": "medium"},
        {"question": "What is your biggest technical weakness and how are you improving it?", "ideal": "Honest self-assessment with concrete improvement steps.", "topic": "Self-Awareness", "difficulty": "easy"},
    ]


def evaluate_answer(question: str, answer: str, role: str) -> dict:
    """Evaluate a candidate's answer using Groq."""
    system = (
        "You are a senior interviewer evaluating a candidate's spoken response. "
        "Return ONLY a valid JSON object. No markdown, no explanation, no text outside the JSON."
    )
    prompt = f"""Evaluate this interview answer.

Role: {role}
Question: {question}
Candidate Answer: {answer}

Return ONLY this JSON object:
{{
  "score": 7,
  "technical_score": 7,
  "communication_score": 8,
  "feedback": "2-3 sentence feedback about the answer quality",
  "weak_topics": ["topic1"],
  "follow_up": "one follow-up question to probe deeper"
}}

Score 1-10 based on: technical correctness, clarity, and depth."""

    try:
        raw = call_groq([{"role": "user", "content": prompt}], system=system, max_tokens=500)
        print(f"\n🔍 RAW eval response (first 300 chars):\n{raw[:300]}\n")

        result = safe_parse_json_object(raw)

        if result and all(k in result for k in ("score", "feedback", "follow_up")):
            print(f"✅ Evaluation OK | Score: {result.get('score')}/10")
            return result
        else:
            print("❌ Evaluation JSON missing required keys")

    except RuntimeError as e:
        print(f"❌ Groq API call failed in evaluate_answer: {e}")
    except Exception as e:
        print(f"❌ Unexpected error in evaluate_answer: {e}")

    return {"score": 5, "technical_score": 5, "communication_score": 5,
            "feedback": "Could not evaluate automatically. Please review your answer.", "weak_topics": [], "follow_up": ""}


def generate_final_report(role: str, qa_pairs: list) -> str:
    """Generate a holistic performance summary after all questions."""
    system = "You are a career coach writing a post-interview performance report."
    qa_text = "\n\n".join(
        f"Q{i+1}: {item.get('question','')}\nA: {item.get('answer','')}\nScore: {item.get('score', 'N/A')}/10"
        for i, item in enumerate(qa_pairs)
    )
    prompt = (
        f"The candidate just completed a mock interview for the '{role}' role.\n\n"
        f"Q&A pairs with scores:\n{qa_text}\n\n"
        "Write a 150-200 word overall performance summary covering:\n"
        "1. Overall impression and average score\n"
        "2. Key strengths demonstrated\n"
        "3. Areas needing improvement\n"
        "4. Specific advice for the next real interview\n"
        "Use a professional but encouraging tone."
    )
    try:
        return call_groq([{"role": "user", "content": prompt}], system=system, max_tokens=1000)
    except Exception as e:
        print(f"⚠️  Report generation failed: {e}")
        scores = [q.get("score", 0) for q in qa_pairs if isinstance(q.get("score"), int) and q.get("score") > 0]
        avg    = round(sum(scores) / len(scores), 1) if scores else "N/A"
        return f"Interview for {role} completed. Average score: {avg}/10. Review your answers above for improvement areas."


# ─────────────────────────────────────────────
# USER PERSISTENCE
# ─────────────────────────────────────────────

def load_users():
    try:
        if not os.path.exists(USER_FILE):
            return []
        with open(USER_FILE, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, FileNotFoundError) as e:
        print(f"Error loading users: {e}")
        return []


def save_user(email, password):
    try:
        users = load_users()
        users.append({'email': email, 'password': password})
        with open(USER_FILE, 'w') as f:
            json.dump(users, f, indent=2)
        return True
    except Exception as e:
        print(f"Error saving user: {e}")
        return False


# ─────────────────────────────────────────────
# ROUTES – AUTH
# ─────────────────────────────────────────────

@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        if not email or not password:
            flash("❌ Please enter both email and password.")
            return render_template('login.html')
        users = load_users()
        for user in users:
            if user['email'] == email and user['password'] == password:
                session['user'] = email
                return redirect(url_for('dashboard'))
        flash("❌ Invalid email or password. Please register if you don't have an account.")
        return render_template('login.html')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email    = request.form.get('email', '').strip()
        password = request.form.get('password', '').strip()
        if not email or not password:
            flash("❌ Please enter both email and password.")
            return render_template('register.html')
        users = load_users()
        for user in users:
            if user['email'] == email:
                flash("⚠️ User already exists. Please login.")
                return redirect(url_for('login'))
        if save_user(email, password):
            session['user'] = email
            flash("✅ Registration successful!")
            return redirect(url_for('dashboard'))
        else:
            flash("❌ Registration failed. Please try again.")
            return render_template('register.html')
    return render_template('register.html')


@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        flash("Please login to access dashboard.")
        return redirect(url_for('login'))
    return render_template('dashboard.html', user=session['user'])


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('login'))


# ─────────────────────────────────────────────
# ROUTES – INTERVIEW LIFECYCLE
# ─────────────────────────────────────────────

@app.route('/reset_interview')
def reset_interview():
    for key in ['current_role', 'current_question_index', 'answers', 'done', 'llm_questions', 'final_report', '_used_follow_up']:
        session.pop(key, None)
    print("🔄 Interview session reset")
    return '', 204


@app.route('/start_fresh')
def start_fresh():
    for key in ['current_role', 'current_question_index', 'answers', 'done', 'llm_questions', 'final_report', '_used_follow_up']:
        session.pop(key, None)
    flash("✅ Interview reset successfully!")
    return redirect(url_for('dashboard'))


@app.route('/set_role', methods=['POST'])
def set_role():
    """Called when the user picks a role. Generates dynamic questions via Groq."""
    if 'user' not in session:
        return jsonify({"error": "Please login first"}), 401

    data = request.get_json()
    role = data.get('role', 'general').strip().lower()

    print(f"\n{'='*50}")
    print(f"🎯 Starting interview for role: {role}")
    print(f"{'='*50}")

    # Generate fresh LLM questions
    questions = generate_questions(role)

    session['current_role']           = role
    session['current_question_index'] = 0
    session['llm_questions']          = questions
    session['answers']                = []
    session['done']                   = False
    session['final_report']           = ""
    session['_used_follow_up']        = False

    first_q_text = questions[0]["question"]
    ai_reply     = f"Great! Let's begin your {role} mock interview. Here's your first question: {first_q_text}"

    print(f"✅ First question: {first_q_text}")

    return jsonify({
        "success":         True,
        "role":            role,
        "first_question":  first_q_text,
        "ai_reply":        ai_reply,
        "total_questions": len(questions),
    })


@app.route('/process_audio', methods=['POST'])
def process_audio():
    """Receives audio, transcribes it, evaluates with Groq, returns next question."""
    if 'user' not in session:
        return jsonify({"error": "Please login first"}), 401

    if 'audio' not in request.files:
        return jsonify({"error": "No audio file provided"}), 400

    uploaded_audio = request.files['audio']
    if uploaded_audio.filename == '':
        return jsonify({"error": "No audio file selected"}), 400

    input_path  = "static/temp_input.webm"
    output_path = "static/converted.wav"

    try:
        uploaded_audio.save(input_path)

        # ── Convert audio ──────────────────────────────────────
        audio = AudioSegment.from_file(input_path)
        audio.export(output_path, format="wav")

        # ── Speech-to-text ─────────────────────────────────────
        recognizer = sr.Recognizer()
        recognizer.energy_threshold        = 4000
        recognizer.dynamic_energy_threshold = True
        recognizer.pause_threshold         = 1.5
        recognizer.phrase_threshold        = 0.3
        recognizer.non_speaking_duration   = 1.5

        with sr.AudioFile(output_path) as source:
            recognizer.adjust_for_ambient_noise(source, duration=0.5)
            audio_data = recognizer.record(source)
            transcript = recognizer.recognize_google(audio_data, language='en-US', show_all=False)

        print(f"\n📝 Transcript: {transcript}")

        # ── Session validation ─────────────────────────────────
        if 'current_role' not in session or 'llm_questions' not in session:
            return jsonify({"error": "Interview not initialised. Please select a role first."})

        role          = session['current_role']
        current_index = session['current_question_index']
        questions     = session['llm_questions']

        if current_index < 0 or current_index >= len(questions):
            session['current_question_index'] = 0
            first_q  = questions[0]["question"]
            ai_reply = f"Let's restart your {role} interview. First question: {first_q}"
            tts = gTTS(text=ai_reply, lang='en', slow=False)
            tts.save("static/ai_reply.mp3")
            return jsonify({"transcript": transcript, "ai_reply": ai_reply,
                            "audio_url": f"/static/ai_reply.mp3?v={_md5(ai_reply)}",
                            "done": False, "evaluation": {}})

        # ── Evaluate the answer ────────────────────────────────
        current_question = questions[current_index]["question"]
        evaluation = evaluate_answer(current_question, transcript, role)
        print(f"📊 Score: {evaluation.get('score')}/10")

        # Store answer + evaluation
        session['answers'].append({
            "question":  current_question,
            "answer":    transcript,
            "ideal":     questions[current_index].get("ideal", ""),
            "score":     evaluation.get("score", 0),
            "feedback":  evaluation.get("feedback", ""),
            "follow_up": evaluation.get("follow_up", ""),
        })

        # ── Decide next step ───────────────────────────────────
        follow_up_q = evaluation.get("follow_up", "").strip()
        next_index  = current_index + 1
        using_follow_up = bool(follow_up_q) and not session.get('_used_follow_up', False)

        if using_follow_up:
            session['_used_follow_up']        = True
            session['current_question_index'] = next_index
            session['done']                   = False
            ai_reply = follow_up_q
        elif next_index < len(questions):
            session['_used_follow_up']        = False
            session['current_question_index'] = next_index
            session['done']                   = False
            ai_reply = questions[next_index]["question"]
        else:
            session['done'] = True
            final_report    = generate_final_report(role, session['answers'])
            session['final_report'] = final_report
            ai_reply = (
                "Excellent! You've completed all the questions. "
                "Head to your summary page to see your detailed performance report."
            )

        print(f"➡️  Next: {ai_reply[:80]}...")

        # ── TTS ────────────────────────────────────────────────
        tts = gTTS(text=ai_reply, lang='en', slow=False)
        tts.save("static/ai_reply.mp3")

        for p in (input_path, output_path):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except Exception:
                pass

        return jsonify({
            "transcript": transcript,
            "ai_reply":   ai_reply,
            "audio_url":  f"/static/ai_reply.mp3?v={_md5(ai_reply)}",
            "done":       session.get('done', False),
            "evaluation": evaluation,
        })

    except sr.UnknownValueError:
        return jsonify({"error": "Sorry, I couldn't understand your audio. Please speak more clearly."})
    except sr.RequestError as e:
        return jsonify({"error": f"Speech recognition service error: {e}"})
    except Exception as e:
        print(f"❌ Processing error: {e}")
        return jsonify({"error": "An error occurred while processing your audio. Please try again."})


# ─────────────────────────────────────────────
# ROUTES – SUMMARY
# ─────────────────────────────────────────────

@app.route('/summary')
def summary():
    if 'user' not in session:
        return redirect(url_for('login'))
    answers      = session.get('answers', [])
    final_report = session.get('final_report', '')
    role         = session.get('current_role', 'general')
    scores       = [a.get('score', 0) for a in answers if isinstance(a.get('score'), int) and a.get('score') > 0]
    avg_score    = round(sum(scores) / len(scores), 1) if scores else None
    return render_template("summary.html", answers=answers, final_report=final_report,
                           role=role, avg_score=avg_score)


# ─────────────────────────────────────────────
# DEBUG ROUTE (remove in production)
# ─────────────────────────────────────────────

@app.route('/debug_groq')
def debug_groq():
    """Test Groq connectivity from within Flask context."""
    if 'user' not in session:
        return jsonify({"error": "Login required"}), 401
    try:
        raw = call_groq(
            [{"role": "user", "content": 'Return only: {"status": "ok"}'}],
            system="Return only valid JSON."
        )
        return jsonify({"success": True, "raw_response": raw})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


# ─────────────────────────────────────────────
# UTILITY
# ─────────────────────────────────────────────

def _md5(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()[:8]


# ─────────────────────────────────────────────
# ERROR HANDLERS
# ─────────────────────────────────────────────

@app.errorhandler(404)
def not_found(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    return render_template('500.html'), 500


if __name__ == '__main__':
    app.run(debug=True)