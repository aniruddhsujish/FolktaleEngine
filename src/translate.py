import os

import requests
from dotenv import load_dotenv

load_dotenv()

SARVAM_TRANSLATE_ENDPOINT = "https://api.sarvam.ai/translate"


def translate_line(
    text: str,
    target_language_code: str = "kn-IN",
    mode: str = "classic-colloquial",
    speaker_gender: str = "Female",
) -> str:
    """Translate one English line to the target language; return the trasnlated string"""
    api_key = os.environ["SARVAM_API_KEY"]

    response = requests.post(
        SARVAM_TRANSLATE_ENDPOINT,
        headers={"api-subscription-key": api_key},
        json={
            "input": text,  # keep <= 1000 chars (mayura:v1)
            "source_language_code": "en-IN",
            "target_language_code": target_language_code,
            "model": "mayura:v1",
            "mode": mode,  # classic-colloquial = storyteller register
            "speaker_gender": speaker_gender,  # match the voice's gender (gendered grammar)
            "output_script": "fully-native",  # Kannada script out, not roman
            "numerals_format": "native",
        },
        timeout=60,
    )
    response.raise_for_status()
    return response.json()["translated_text"]


if __name__ == "__main__":
    english = "Once upon a time, in a dense forest, there lived a clever fox"
    print(translate_line(english))
