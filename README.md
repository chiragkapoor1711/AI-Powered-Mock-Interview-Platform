# 🎤 VocaView – AI-Powered Mock Interview Platform  

An intelligent, full-stack mock interview platform that simulates real interview environments using **LLM + Speech Processing**. It helps users practice interviews with AI-generated questions, real-time voice interaction, and detailed performance analysis.

---

## 🚀 Features  

- 🤖 **AI Interviewer (LLM-based)**  
  - Uses Groq LLaMA 3.3 70B for role-specific interview questions  
  - Dynamic follow-up questions using prompt chaining  

- 🎙️ **Voice-Based Interaction**  
  - Speech-to-Text using `SpeechRecognition + Google STT`  
  - Text-to-Speech using `gTTS`  
  - Audio processing with `pydub/ffmpeg`  

- 📊 **AI Evaluation Engine**  
  - Scores answers (1–10) based on:  
    - Accuracy  
    - Clarity  
    - Depth  
  - Generates feedback and improvement suggestions  

- 📈 **Performance Dashboard**  
  - Per-question scores  
  - AI feedback  
  - Overall report  

- 🔐 **Authentication System**  
  - JWT-based login/signup  
  - Secure session management  

---

## 🛠️ Tech Stack  

**Frontend:**  
- HTML  
- CSS  
- JavaScript  

**Backend:**  
- Flask (Python)  

**AI & Speech:**  
- Groq LLM (LLaMA 3.3 70B)  
- SpeechRecognition  
- Google Speech-to-Text  
- gTTS  
- pydub + ffmpeg  

---

## 📂 Project Structure  
