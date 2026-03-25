# EchoSafe: The Hands-Free Industrial Safety Guard

EchoSafe is a completely hands-free, voice-activated industrial safety assistant. It is designed for high-risk environments (construction, chemical plants, factories) where workers cannot look at screens or use their hands.

## Tech Stack
* **Frontend**: Vanilla JS, HTML5, CSS3, Browser Web Speech API
* **Backend**: Python Flask
* **AI Engine**: Google Gemini 1.5 Pro
* **Voice Engine**: Murf AI Falcon TTS

## Prerequisites
1. Python 3.9+
2. A [Google Gemini API Key](https://aistudio.google.com/)
3. A [Murf AI API Key](https://murf.ai/)
4. Google Chrome (required for full Web Speech API support)

## Setup Instructions

### 1. Backend Configuration
Navigate to the `backend` directory and install the requirements:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows use: venv\Scripts\activate
pip install -r requirements.txt