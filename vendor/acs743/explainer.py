"""Extracted ExplainerEngine.generate_script from naqashafzal/AI-Content-Studio.
Only the script stage is included. Inject a local evidence-aware text client. MIT.
"""
import os, json

class ExplainerEngine:
    def __init__(self, folder, target, client):
        self.workspace_dir=folder
        self.target_duration=target
        self.language="Vietnamese"
        self.text_engine="Auto Review Studio"
        self.google_client=client

    def log(self, *args):pass

    def generate_script(self, transcript: str) -> list:
        script_file = os.path.join(self.workspace_dir, "script.json")
        if os.path.exists(script_file):
            self.log("Script already generated. Skipping AI generation...", 0.40)
            with open(script_file, 'r', encoding='utf-8') as f:
                return json.load(f)
                
        self.log(f"Generating explainer script in {self.language} using {self.text_engine}...", 0.40)
        
        prompt = f"""You are an expert movie explainer script writer. Read this movie transcript and write a highly engaging {self.target_duration} explainer script.

CRITICAL REQUIREMENT:
Your entire output script (all 'text' fields) MUST be written in {self.language}. Do NOT write the voiceover in English unless {self.language} is English.

Return ONLY a valid JSON array of objects. Each object must have:
- "text": The voiceover text (1-3 sentences)
- "start_timestamp": The exact timestamp (HH:MM:SS) in the video from the transcript where the scene occurs.
- "end_timestamp": The exact timestamp (HH:MM:SS) where the scene ends.

Here is the transcript:
{transcript[:50000]} # Limit to 50k chars for safety if not using Gemini
"""
        response_text = self.google_client._generate_text(prompt, as_json=True)
        
        # Clean JSON
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0].strip()
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0].strip()
            
        script_data = json.loads(response_text)
        
        with open(script_file, 'w', encoding='utf-8') as f:
            json.dump(script_data, f, indent=4)
            
        return script_data
        

