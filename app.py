import os
import json
import uuid
import random
import requests
import base64
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS

from google import genai
from google.genai import types

# ==========================================
# 1. INITIALIZATION & CONFIG
# ==========================================
app = Flask(__name__)
CORS(app)

# --- HARDCODED KEYS ---
gemini_api_key = "AIzaSyA_d7_uQSeeYXiuQrr4xJeLsEW3O8x-Gtw" 
MURF_API_KEY = "ap2_d88a6063-4e0c-4a26-a2e7-078f0fd655ac"

client = genai.Client(api_key=gemini_api_key) if gemini_api_key else None

SYSTEM_PROMPT = """You are EchoSafe, an AI safety assistant for industrial workers in 
HIGH-RISK environments. Workers are using VOICE. 
RULES: 
1) Be direct, calm, and authoritative. 
2) ALWAYS structure your response into two spoken parts: First, provide a brief 1-sentence SUMMARY of the situation, query, or uploaded image. Second, clearly state the IMPORTANT ACTIONS the worker needs to take.
3) For critical emergencies, shout the most critical action FIRST, then give the summary and remaining important steps.
4) Respond in the SAME LANGUAGE the worker used. 
5) Never use markdown bullet points or asterisks — speak in natural, complete sentences so the Text-to-Speech engine reads it perfectly. Use transitional phrases like 'Situation recognized.' and 'Important steps to follow are.'"""

# ==========================================
# 2. STATIC SAFETY DATA
# ==========================================
SAFETY_PROTOCOLS = {
    "fire_emergency": [
        "Immediately activate the nearest fire alarm pull station.",
        "Evacuate the area using designated emergency exits.",
        "Crawl low under smoke to minimize inhalation."
    ],
    "chemical_spill": [
        "Evacuate the immediate area of the spill immediately.",
        "Do not touch or attempt to clean the spill without HazMat gear.",
        "If exposed, use the emergency shower for 15 minutes."
    ],
    "gas_leak": [
        "Stop all work and shut down spark-producing equipment.",
        "Evacuate moving crosswind or upwind.",
        "Do not use mobile phones within the hazard zone."
    ],
    "medical_emergency": [
        "Call emergency services or site medical staff immediately.",
        "Do not move the injured person unless in immediate danger.",
        "Apply direct pressure to any severe bleeding."
    ],
    "evacuation_procedures": [
        "Stop ongoing tasks and power down tools.",
        "Proceed calmly to the nearest marked emergency exit.",
        "Report to your assigned assembly point outside."
    ]
}

EMERGENCY_KEYWORDS = [
    "fire", "flame", "smoke", "gas leak", "fumes", "chemical", "spill", "acid",
    "electrocuted", "electric shock", "man down", "injured", "accident", 
    "bleeding", "help", "emergency", "danger", "sos", "explosion", "fall"
]

VOICE_CONFIG = {
    "english_male":   {"voiceId": "en-UK-gabriel",  "locale": "en-UK"},
    "english_female": {"voiceId": "en-US-natalie",  "locale": "en-US"},
    "hindi_male":     {"voiceId": "hi-IN-aarav",    "locale": "hi-IN"},
    "hindi_female":   {"voiceId": "hi-IN-priya",    "locale": "hi-IN"}
}

# ==========================================
# 3. CORE LOGIC FUNCTIONS
# ==========================================
def check_alert_level(text: str) -> dict:
    text_lower = text.lower()
    matched = [kw for kw in EMERGENCY_KEYWORDS if kw in text_lower]
    
    if not matched:
        return {"level": "normal", "keywords": [], "category": None, "protocols": []}
        
    critical_triggers = ["fire", "explosion", "gas leak", "man down", "sos", "help", "emergency"]
    is_critical = any(trigger in matched for trigger in critical_triggers)
    
    category = "evacuation_procedures"
    if any(k in matched for k in ["fire", "flame", "smoke", "explosion"]): category = "fire_emergency"
    elif any(k in matched for k in ["chemical", "spill", "acid"]): category = "chemical_spill"
    elif any(k in matched for k in ["gas leak", "fumes"]): category = "gas_leak"
    elif any(k in matched for k in ["man down", "injured", "bleeding"]): category = "medical_emergency"

    return {
        "level": "critical" if is_critical else "warning",
        "keywords": matched,
        "category": category,
        "protocols": SAFETY_PROTOCOLS.get(category, [])
    }

def generate_tts_audio(text: str, voice_key: str) -> str:
    config = VOICE_CONFIG.get(voice_key, VOICE_CONFIG["english_male"])
    url = "https://api.murf.ai/v1/speech/stream"
    
    headers = {
        "Content-Type": "application/json",
        "api-key": MURF_API_KEY
    }
    payload = {
        "voiceId": config["voiceId"],
        "text": text,
        "model": "GEN2",
        "format": "MP3",
        "sampleRate": 24000
    }
    try:
        response = requests.post(url, headers=headers, json=payload)
        if response.status_code != 200:
            print(f"\n❌ MURF API REJECTED REQUEST:")
            return ""
        try:
            return response.json().get("base64", "")
        except:
            return base64.b64encode(response.content).decode('utf-8')
    except Exception as e:
        print(f"Murf TTS Error: {e}")
        return ""

def get_gemini_response(prompt: str, image_b64: str = None) -> str:
    if not client: return "API key missing."
    try:
        contents = []
        
        # --- NEW: Process Image if provided ---
        if image_b64:
            if "," in image_b64:
                mime_type = image_b64.split(";")[0].split(":")[1]
                image_b64 = image_b64.split(",")[1]
            else:
                mime_type = 'image/jpeg'
                
            image_bytes = base64.b64decode(image_b64)
            contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime_type))
            
        contents.append(prompt)

        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
                max_output_tokens=1024, 
            )
        )
        return response.text.strip()
    except Exception as e:
        print(f"Gemini Error: {e}")
        return "System error. Contact your supervisor immediately."

# ==========================================
# 4. FLASK API ROUTES
# ==========================================
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({"status": "ok", "timestamp": datetime.utcnow().isoformat()})

@app.route('/api/query', methods=['POST'])
def handle_query():
    data = request.json
    text = data.get('text', '')
    language = data.get('language', 'English')
    voice_key = data.get('voiceKey', 'english_male')
    image_b64 = data.get('image', None)  # <-- NEW: Capture Image
    
    # If the user drops an image but doesn't speak, create a default prompt
    if image_b64 and not text:
        text = "Analyze this hazard image and tell me what safety steps I need to take."
        
    alert_data = check_alert_level(text)
    
    if alert_data['level'] == 'critical':
        prompt = f"EMERGENCY. Keywords: {alert_data['keywords']}. Language: {language}. First state the absolute most critical immediate action to stay alive. Then, summarize the threat. Finally, state the remaining important steps."
    else:
        prompt = f"Worker Query ({language}): {text}. Provide a brief summary of what the worker is asking or reporting (or summarize the image if provided), followed by the most important instructional steps they need to take."
        
    text_response = get_gemini_response(prompt, image_b64) # <-- Pass image to Gemini
    audio_base64 = generate_tts_audio(text_response, voice_key)
    
    return jsonify({
        "text_response": text_response,
        "audio_base64": audio_base64,
        "alert_level": alert_data['level'],
        "alert_category": alert_data['category'],
        "protocols": alert_data['protocols']
    })

@app.route('/api/briefing', methods=['POST'])
def handle_briefing():
    data = request.json
    worker = data.get('worker_name', 'Operator')
    language = data.get('language', 'English')
    voice_key = data.get('voiceKey', 'english_male')
    
    focus = random.choice(["PPE gear and inspection", "chemical handling protocols", "fire prevention and safety", "evacuation routes and muster points"])
    prompt = f"Generate a comprehensive daily safety briefing for worker '{worker}'. Language: {language}. Focus strictly on: {focus}. Provide actionable steps. Start with 'Good shift, {worker}.' End with 'Stay alert, stay safe.'"
    
    briefing_text = get_gemini_response(prompt)
    audio_base64 = generate_tts_audio(briefing_text, voice_key)
    
    return jsonify({"briefing_text": briefing_text, "audio_base64": audio_base64})

@app.route('/api/sos', methods=['POST'])
def handle_sos():
    data = request.json
    worker = data.get('worker_name', 'Unknown Operator')
    voice_key = data.get('voiceKey', 'english_male')
    
    log_entry = {
        "id": str(uuid.uuid4()),
        "worker": worker,
        "timestamp": datetime.utcnow().isoformat(),
        "type": "MANUAL_SOS"
    }
    try:
        logs = []
        if os.path.exists('sos_logs.json'):
            with open('sos_logs.json', 'r') as f: logs = json.load(f)
        logs.append(log_entry)
        with open('sos_logs.json', 'w') as f: json.dump(logs, f, indent=4)
    except: pass
        
    message = f"S O S activated. Operator {worker} requires immediate assistance. Emergency response team has been deployed to your sector. Secure your area and stay calm until help arrives."
    audio_base64 = generate_tts_audio(message, voice_key)
    
    return jsonify({"message": message, "audio_base64": audio_base64})

if __name__ == '__main__':
    print("🚀 EchoSafe API Server running on http://127.0.0.1:5000")
    app.run(debug=True, port=5000)