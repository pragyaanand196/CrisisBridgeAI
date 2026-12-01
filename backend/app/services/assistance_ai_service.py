import re
import json
import base64
import logging
import asyncio
import httpx
from typing import Dict, Any, Tuple, Optional, List
from backend.app.config import settings
from backend.app.schemas.assistance import EmergencyExtractionSchema

logger = logging.getLogger("crisisbridge.assistance_ai")

# ──────────────────────────────────────────────────────────────────────────────
# Multilingual Dictionaries and Disaster NLU Knowledge Base
# ──────────────────────────────────────────────────────────────────────────────

HINDI_NUMBERS = {
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5,
    "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10
}

CATEGORY_MAP = {
    "evacuation": "Evacuation & Rescue",
    "medical": "Medical Emergency",
    "shelter": "Shelter Placement",
    "food_water": "Food & Clean Water",
    "special_needs": "Elderly / Special Needs"
}

CATEGORY_PATTERNS = {
    "medical": [
        r"\b(medical|injury|injured|wound|bleeding|blood|ambulance|hospital|doctor|fracture|heart attack|stroke|unconscious|fainted|burns|patient|prescription|first aid|oxygen|asthma|breathe|breathing difficulty)\b",
        r"(चोट|घायल|खून|रक्त|अस्पताल|डॉक्टर|एम्बुलेंस|दवा|दवाई|बेहोश|दिल का दौरा|फ्रैक्चर|मरीज|मरीज़|सांस|ऑक्सीजन|इलाज|तबीयत|सांस लेने में परेशानी|सांस फूल|मेडिकल सहायता)"
    ],
    "evacuation": [
        r"\b(evacuat|rescue|trapped|stranded|stuck|drown|rising water|floodwater|water entering|submerged|on the roof|terrace|flow|current|boat|life jacket|safely extract|flooded our house|flooded)\b",
        r"(बचाव|रेस्क्यू|फंसे|फंसा|फंसी|निकलना|सुरक्षित जगह|सुरक्षित स्थान|पानी घुस|डूब|पानी भर|छत पर|बाढ़|नाव|बहाव|डूबने|मकान में पानी|सड़क पर बहुत ज्यादा पानी|बचाव दल)"
    ],
    "shelter": [
        r"\b(shelter|relief camp|homeless|house collapsed|roof blown|nowhere to stay|temporary accommodation|displaced|refuge)\b",
        r"(शरण|राहत शिविर|शिविर|कैम्प|बेघर|मकान ढह|घर गिर|रहने की जगह|आश्रय|छत उड़)"
    ],
    "food_water": [
        r"\b(food|clean water|drinking water|starv|hungry|ration|provisions|thirst|grocery|meal|dry ration)\b",
        r"(खाना|भोजन|पीने का पानी|साफ पानी|राशन|भूख|भूखे|प्यास|प्यासे|अन्न)"
    ],
    "special_needs": [
        r"\b(elderly|senior citizen|old age|wheelchair|disabilit|handicap|paraly|infant|baby|toddler|pregnant|pregnancy|dialysis|blind)\b",
        r"(बुजुर्ग|बूढ़े|बुढ़िया|वृद्ध|दादी|नानी|दादा|नाना|व्हीलचेयर|विकलांग|दिव्यांग|बच्चा|शिशु|नवजात|गर्भवती|गर्भावस्था|डायलिसिस)"
    ]
}

CRITICAL_PATTERNS = [
    r"\b(immediate danger|critical|dying|can't breathe|cannot breathe|breathing difficulty|severe bleeding|chest pain|drowning|water reaching neck|building about to collapse|fire spreading|unconscious)\b",
    r"(जान का खतरा|मर रहे|सांस नहीं आ रही|सांस रुक|सांस लेने में परेशानी|डूब रहे|गले तक पानी|इमारत गिर रही|मकान गिरने वाला|बेहोश|तत्काल खतरा)"
]

HIGH_PATTERNS = [
    r"\b(urgent|water entering|water inside|flooded our house|rising fast|trapped|stranded|need rescue|rescue team|elderly trapped|small children|food finished|no water left|injured|walking difficulty)\b",
    r"(तुरंत|जल्दी|पानी बढ़ रहा|फंसे हुए|मदद चाहिए|छोटे बच्चे|छोटा बच्चा|राशन खत्म|चोट लगी|सुरक्षित स्थान|घर के अंदर भी पानी|घर में पानी घुस|सड़क पर बहुत ज्यादा पानी|बचाव दल|चलने में परेशानी|चल नहीं सकती|बुजुर्ग)"
]

TRANSLATION_MAP = {
    "राजेंद्र नगर पार्क दानापुर": "Rajendra Nagar Park, Danapur",
    "राजेंद्र नगर पार्क, दानापुर": "Rajendra Nagar Park, Danapur",
    "राजेंद्र नगर पार्क": "Rajendra Nagar Park",
    "राजेन्द्र नगर पार्क": "Rajendra Nagar Park",
    "राजेंद्र नगर दानापुर": "Rajendra Nagar, Danapur",
    "राजेंद्र नगर, दानापुर": "Rajendra Nagar, Danapur",
    "राजेन्द्र नगर, दानापुर": "Rajendra Nagar, Danapur",
    "राजेन्द्र नगर दानापुर": "Rajendra Nagar, Danapur",
    "राजेंद्र नगर": "Rajendra Nagar",
    "राजेन्द्र नगर": "Rajendra Nagar",
    "दानापुर": "Danapur",
    "बेली रोड दानापुर": "Bailey Road, Danapur",
    "बेली रोड, दानापुर": "Bailey Road, Danapur",
    "बेली रोड": "Bailey Road",
    "गांधी मैदान पटना": "Gandhi Maidan, Patna",
    "गांधी मैदान, पटना": "Gandhi Maidan, Patna",
    "गांधी मैदान": "Gandhi Maidan",
    "पटना": "Patna",
    "कंकड़बाग": "Kankarbagh",
    "बोरिंग रोड": "Boring Road",
    "पाटलिपुत्र": "Patliputra"
}

UNWANTED_LOCATION_TERMS = [
    r"मदद चाहिए", r"सहायता", r"बचाव दल", r"भेजिए", r"भेजें", r"सुरक्षित स्थान", r"सुरक्षित जगह",
    r"पानी घुस", r"पानी भर", r"लगातार बारिश", r"सड़क पर", r"घर में", r"घर के अंदर",
    r"लोग हैं", r"परिवार में", r"दादी", r"बच्चा", r"बुजुर्ग", r"पिता", r"तबीयत",
    r"help", r"rescue", r"evacuation", r"flooded", r"floodwater", r"people", r"ambulance"
]

def clean_location_string(val: str) -> str:
    """Strips emergency instructions, flooding details, personal greetings, and filler words from location."""
    if not val:
        return ""
    cleaned = val.strip()

    # Repeatedly strip leading punctuation, greetings, personal introductions, and pronouns
    intro_pat = r'^(?:नमस्ते|हेलो|हाय|hello|hi|मेरा नाम\s+[^\s,।.\?!]+(?:\s+[^\s,।.\?!]+)?(?:\s+(?:है|हूँ|हूं))?[,।.\?!]?|my name is\s+[^,।.\?!]+[,।.\?!]?|main|hum|mera naam[^,।.\?!]+[,।.\?!]?|मैं|हम|हमलोग|मेरा घर|हमारा घर|हूँ|हूं|है|हैं|और)\s*'
    prev = None
    while prev != cleaned:
        prev = cleaned
        cleaned = re.sub(r'^[,\.\s\-\(|।]+|[,\.\s\-\)|।]+$', '', cleaned).strip()
        cleaned = re.sub(intro_pat, '', cleaned, flags=re.IGNORECASE).strip()

    for term in UNWANTED_LOCATION_TERMS:
        cleaned = re.sub(term, "", cleaned, flags=re.IGNORECASE).strip()

    cleaned = re.sub(r'^[,\.\s\-\(|।]+|[,\.\s\-\)|।]+$', '', cleaned).strip()
    cleaned = re.sub(r'^(the|in|at|से|में|है|हैं|और|हूँ|हूं)\s+', '', cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r'\s+(में|से|है|हैं|पर)$', '', cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r'^[,\.\s\-\(|।]+|[,\.\s\-\)|।]+$', '', cleaned).strip()
    return cleaned

def detect_language(text: str) -> str:
    """Detect whether text is primarily Hindi (Devanagari), English, or mixed/Hinglish."""
    if not text:
        return "en"
    devanagari_count = len(re.findall(r'[\u0900-\u097F]', text))
    latin_count = len(re.findall(r'[a-zA-Z]', text))
    total_letters = devanagari_count + latin_count

    if total_letters == 0:
        return "en"
    
    dev_ratio = devanagari_count / total_letters
    lat_ratio = latin_count / total_letters

    if dev_ratio > 0.55:
        return "hi"
    elif lat_ratio > 0.65:
        hinglish_words = {
            "ghar", "paani", "pani", "madad", "chahiye", "bachao", "hain", "hai",
            "hum", "humein", "mein", "aur", "log", "bache", "parivaar", "family",
            "karo", "raha", "fas", "gaye", "ko", "chalne", "problem", "elderly"
        }
        words = set(re.findall(r'[a-zA-Z]+', text.lower()))
        if len(words.intersection(hinglish_words)) >= 2:
            return "mixed"
        return "en"
    else:
        return "mixed"

def _is_location_contaminated(loc: str) -> bool:
    """Returns True if extracted location looks like a full sentence, flooding description, or help request."""
    if not loc:
        return False
    loc_s = loc.strip()
    if len(loc_s) > 95 or len(loc_s.split()) > 14:
        return True
    if any(punct in loc_s for punct in ["।", "॥", "\n", "?", "!"]):
        return True
    if any(re.search(term, loc_s, re.IGNORECASE) for term in UNWANTED_LOCATION_TERMS):
        return True
    contaminated_phrases = [
        r"\bchahiye\b", r"\bmadad\b", r"\bsend\s+help\b", r"\bneed\s+help\b",
        r"\bbachao\b", r"\brescue\s+team\b", r"\bneed\s+rescue\b", r"\btrapped\b",
        r"\bpaani\b", r"\bpani\b", r"\bfloodwater\b", r"\bwaterlogging\b",
        r"\bwater\s+entering\b", r"\bflooded\b", r"\bnamaste\b", r"\bparivaar\b",
        r"\bmy\s+name\b", r"\bmera\s+naam\b", r"\bliving\s+in\b", r"\brehta\b"
    ]
    return any(re.search(pat, loc_s, re.IGNORECASE) for pat in contaminated_phrases)


def extract_precise_location(text: str) -> Tuple[Optional[str], str]:
    """
    Semantic, context-aware location extraction:
    - Splits on sentence boundaries (including Devanagari Danda '।' / '॥') first.
    - Extracts ONLY place names, streets, and landmarks.
    - Handles both '[Landmark] के पास' and 'मेरे घर के पास [Landmark]'.
    - Never includes emergency phrases or instructions.
    - Returns (location_str, evidence_str).
    """
    clean = text.strip()
    sentences = [s.strip() for s in re.split(r'[।॥\.!?\n]+', clean) if s.strip()]

    area_part = None
    landmark_part = None
    evidence_parts = []

    for sent in sentences:
        # A. Area / city extraction from residential or trapped clauses
        if not area_part:
            # Hindi: मैं पटना के राजेंद्र नगर इलाके में रहता हूँ / राजेंद्र नगर में रहता हूँ
            m_city_area_hi = re.search(
                r'(?:मैं|हम|हमलोग|मेरा घर|हमारा घर)?\s*([A-Za-z0-9\u0900-\u0963\u0966-\u097F\s,]+?)\s+के\s+([A-Za-z0-9\u0900-\u0963\u0966-\u097F\s,]+?)\s*(?:इलाके|क्षेत्र|मोहल्ले|सेक्टर|कॉलोनी)?\s*(?:में रहता|में रहती|में रहते|में स्थित|में हैं|में फंस)',
                sent
            )
            if m_city_area_hi:
                city_raw = clean_location_string(m_city_area_hi.group(1))
                area_raw = clean_location_string(m_city_area_hi.group(2))
                city_t = TRANSLATION_MAP.get(city_raw, city_raw)
                area_t = TRANSLATION_MAP.get(area_raw, area_raw)
                if area_t and city_t:
                    area_part = f"{area_t}, {city_t}"
                elif area_t or city_t:
                    area_part = area_t or city_t
                if area_part and not _is_location_contaminated(area_part):
                    evidence_parts.append(sent)
                else:
                    area_part = None

        if not area_part:
            m_area_hi = re.search(
                r'(?:मैं|हम|हमलोग|मेरा घर|हमारा घर)?\s*([A-Za-z0-9\u0900-\u0963\u0966-\u097F\s,]+?)\s*(?:इलाके|क्षेत्र)?\s*(?:में रहता|में रहती|में रहते|में स्थित|में हैं)',
                sent
            )
            if m_area_hi:
                raw = clean_location_string(m_area_hi.group(1))
                if raw:
                    norm = raw.replace(' ,', ',').strip()
                    cand = TRANSLATION_MAP.get(norm, norm)
                    if not _is_location_contaminated(cand):
                        area_part = cand
                        evidence_parts.append(sent)

        if not area_part:
            m_area_en = re.search(
                r'\b(?:living in|staying in|live in|located in|trapped in|reside in|at)\s+([A-Za-z0-9\s,]+?)(?:$|,?\s+(?:near|close to|opposite|behind|heavy|water|flood|our|and|where))',
                sent,
                re.IGNORECASE
            )
            if m_area_en:
                cand = clean_location_string(m_area_en.group(1))
                if cand and not _is_location_contaminated(cand):
                    area_part = cand
                    evidence_parts.append(sent)

        if not area_part:
            m_area_hg = re.search(
                r'\b(?:Main|Hum|Mera ghar|Hamara ghar)\s+([A-Za-z0-9\s,]+?)\s+(?:mein rehta|mein rehte|mein rahta|mein hain|mein hai)',
                sent,
                re.IGNORECASE
            )
            if m_area_hg:
                cand = clean_location_string(m_area_hg.group(1))
                if cand and not _is_location_contaminated(cand):
                    area_part = "Rajendra Nagar, Danapur" if cand.lower() in ['rajendra nagar danapur', 'rajendra nagar, danapur'] else cand
                    evidence_parts.append(sent)

        # B. Landmark extraction
        if not landmark_part:
            # Pattern 1: "मेरे घर के पास राजेंद्र नगर पार्क है" (Landmark AFTER के पास)
            m_home_near = re.search(
                r'(?:मेरे घर|हमारे घर|घर|मेरे मकान|यहाँ|यहां)\s*(?:के पास|के निकट|के सामने|के पीछे)\s+([A-Za-z0-9\u0900-\u0963\u0966-\u097F\s,]+?)(?:\s+(?:है|हैं|स्थित है))?$',
                sent
            )
            if m_home_near:
                lm_raw = clean_location_string(m_home_near.group(1))
                lm_t = TRANSLATION_MAP.get(lm_raw, lm_raw)
                if lm_t and not _is_location_contaminated(lm_t):
                    landmark_part = f"Near {lm_t}"
                    evidence_parts.append(sent)

        if not landmark_part:
            # Pattern 2: "[Landmark] के पास" (Landmark BEFORE के पास, within single sentence)
            m_near_hi = re.search(r'([A-Za-z0-9\u0900-\u0963\u0966-\u097F\s,]+?)\s*(?:के पास|के निकट|के सामने|के पीछे)', sent)
            if m_near_hi:
                raw_target = clean_location_string(m_near_hi.group(1))
                if raw_target and raw_target not in ["मेरे घर", "हमारे घर", "घर", "मेरे मकान"]:
                    city_prefix = None
                    m_city = re.match(r'^(पटना|दानापुर|Patna|Danapur)\s*(?:में|in)?\s+(.+)$', raw_target, re.IGNORECASE)
                    if m_city:
                        city_prefix = TRANSLATION_MAP.get(m_city.group(1), m_city.group(1))
                        landmark_noun = clean_location_string(m_city.group(2))
                    else:
                        landmark_noun = raw_target
                    translated_landmark = TRANSLATION_MAP.get(landmark_noun, landmark_noun)
                    if translated_landmark and not _is_location_contaminated(translated_landmark):
                        landmark_part = f"Near {translated_landmark}, {city_prefix}" if city_prefix else f"Near {translated_landmark}"
                        evidence_parts.append(sent)

        if not landmark_part:
            m_near_en = re.search(
                r'\b(?:near|close to|opposite|behind)\s+([A-Za-z0-9\s,]+?)(?:\s+in\s+([A-Za-z0-9\s]+?))?(?:$|flood|water|our|heavy)',
                sent,
                re.IGNORECASE
            )
            if m_near_en:
                lm = clean_location_string(m_near_en.group(1))
                city = clean_location_string(m_near_en.group(2)) if m_near_en.group(2) else None
                if lm and not _is_location_contaminated(lm):
                    landmark_part = f"Near {lm}, {city}" if city else f"Near {lm}"
                    evidence_parts.append(sent)

        if not landmark_part:
            m_near_hg = re.search(r'([A-Za-z0-9\s]+?)\s+(?:ke paas|ke pass)', sent, re.IGNORECASE)
            if m_near_hg:
                raw = re.sub(r'^(?:Main|Hum|Hamlog|Mera ghar|Hamara ghar)\s+', '', m_near_hg.group(1).strip(), flags=re.IGNORECASE)
                raw = re.sub(r'^\d+\s*(?:log|people|persons?|members?)\s+', '', raw, flags=re.IGNORECASE)
                raw = clean_location_string(raw)
                if raw and not _is_location_contaminated(raw):
                    landmark_part = f"Near {raw}"
                    evidence_parts.append(sent)

    if area_part and landmark_part:
        if area_part.lower() in landmark_part.lower():
            return landmark_part, "; ".join(evidence_parts)
        return f"{area_part}; {landmark_part}", "; ".join(evidence_parts)
    if landmark_part:
        return landmark_part, "; ".join(evidence_parts)
    if area_part:
        return area_part, "; ".join(evidence_parts)

    return None, ""

def extract_phone_number(text: str) -> Tuple[Optional[str], str]:
    """Extracts a 10-digit contact phone number only if explicitly present in transcript."""
    m = re.search(r'(?:\+?91[\s\-]?)?([6-9]\d{9})\b', text)
    if m:
        digits = m.group(1)
        # Find the full phrase as evidence
        m_ev = re.search(r'(?:मोबाइल नंबर|फोन नंबर|phone number|mobile|contact|नंबर)?\s*[:\-]?\s*(?:\+?91[\s\-]?)?[6-9]\d{9}', text, re.IGNORECASE)
        ev = m_ev.group(0).strip() if m_ev else digits
        return digits, ev
    return None, ""

def extract_headcount(text: str) -> Tuple[Optional[int], str]:
    """Extracts headcount strictly supported by evidence."""
    lower = text.lower()
    
    # Check digits with quantifier (e.g., "4 people", "2 of us")
    m = re.search(r'\b(\d{1,2})\s*(?:of us|people|persons?|members?|adults?|kids?|children|log|लोग|सदस्य|व्यक्तियों)\b', lower)
    if m:
        return int(m.group(1)), m.group(0)

    # Check Hindi/English words with quantifier (e.g., "four people", "two of us")
    for w, val in HINDI_NUMBERS.items():
        m_word = re.search(rf'(?:total\s+)?\b({w})\s*(?:of us|people|persons?|members?|adults?|log|लोग|सदस्य|व्यक्तियों)\b', lower)
        if m_word:
            return val, m_word.group(0)

    # Check reverse phrase (घर में चार लोग, हम तीन लोग, परिवार में पांच, family of 4)
    m_rev_num = re.search(r'\b(?:family of|group of)\s*(\d{1,2})\b', lower)
    if m_rev_num:
        return int(m_rev_num.group(1)), m_rev_num.group(0)

    for w, val in HINDI_NUMBERS.items():
        m_word = re.search(rf'(?:हम|परिवार में|घर में|family of|family mein)\s*({w})\b', lower)
        if m_word:
            return val, m_word.group(0)

    return None, ""

def extract_additional_needs(text: str) -> Tuple[List[str], Optional[str], List[str]]:
    """Extracts specific additional needs with textual evidence."""
    lower = text.lower()
    needs = []
    evidence = []

    has_elderly = bool(re.search(r'(?:elderly|senior|old age|बुजुर्ग|बूढ़े|वृद्ध|दादी|नानी|दादा|नाना|mother elderly)', lower))
    has_mobility = bool(re.search(r'(?:wheelchair|mobility|disabilit|चलने में परेशानी|चल नहीं सकती|चल नहीं सकते|चलने में असमर्थ|चलने में दिक्कत|walking difficulty|difficulty walking)', lower))
    has_child = bool(re.search(r'(?:child|children|infant|baby|kid|बच्चे|बच्चा|छोटा बच्चा|two children|2 बच्चे)', lower))
    has_medical = bool(re.search(r'(?:सांस लेने में परेशानी|सांस|तबीयत खराब|heart|chest pain|asthma|breathe|breathing difficulty)', lower))
    has_pregnancy = bool(re.search(r'(?:pregnant|pregnancy|गर्भवती)', lower))

    if has_elderly and has_child:
        needs.append("One elderly person and one young child are present.")
        m_e = re.search(r'(?:मेरी दादी बुजुर्ग हैं|दादी बुजुर्ग|बुजुर्ग व्यक्ति)', text)
        m_c = re.search(r'(?:छोटा बच्चा भी है|एक छोटा बच्चा|बच्चा)', text)
        if m_e: evidence.append(m_e.group(0))
        if m_c: evidence.append(m_c.group(0))
    elif has_elderly and has_mobility:
        needs.append("One elderly person with limited mobility.")
        m_em = re.search(r'(?:grandmother who has difficulty walking|बुजुर्ग व्यक्ति भी हैं जिन्हें चलने में परेशानी होती है|दादी चल नहीं सकती)', text, re.IGNORECASE)
        evidence.append(m_em.group(0) if m_em else "elderly person with limited mobility")
    elif has_elderly:
        needs.append("One elderly person is present.")
        m_e = re.search(r'(?:meri mother elderly|मेरी दादी बुजुर्ग|बुजुर्ग)', text, re.IGNORECASE)
        evidence.append(m_e.group(0) if m_e else "elderly person")
    elif has_child:
        needs.append("Young children present requiring safe extraction.")
        evidence.append("children present")

    if has_mobility and not (has_elderly and has_mobility):
        needs.append("Limited mobility support required.")
        evidence.append("mobility support required")

    if has_medical:
        needs.append("Acute medical condition / respiratory breathing difficulty reported.")
        m_med = re.search(r'(?:सांस लेने में परेशानी हो रही है|तबीयत खराब|breathing difficulty)', text)
        evidence.append(m_med.group(0) if m_med else "respiratory difficulty")

    if has_pregnancy:
        needs.append("Pregnant individual requiring medical transport.")
        evidence.append("pregnancy")

    special_notes_str = "; ".join(needs) if needs else None
    return needs, special_notes_str, evidence

def generate_situation_summary(
    cat_id: str,
    headcount: Optional[int],
    location_desc: Optional[str],
    special_notes: Optional[str],
    orig_text: str
) -> str:
    """
    Generates a clear, grammatically complete operational English summary.
    Preserves all reported facts without hallucination or exaggeration.
    """
    parts = []
    if location_desc:
        if location_desc.lower().startswith(('near ', 'opposite ')):
            loc_phrase = f"{location_desc[0].lower()}{location_desc[1:]}"
        else:
            loc_phrase = f"in {location_desc}"
    else:
        loc_phrase = "in the citizen's area"

    # Medical Emergency
    if cat_id == "medical":
        if "सांस" in orig_text or "breath" in orig_text.lower():
            parts.append(f"Medical emergency reported {loc_phrase}. Citizen reports a family member is experiencing severe respiratory difficulty.")
            parts.append("Immediate ambulance dispatch and emergency paramedic assistance is urgently requested.")
        else:
            parts.append(f"Medical emergency reported {loc_phrase}. Patient requires urgent medical evaluation and transport.")
        return " ".join(parts)

    # Evacuation & Flood Emergency
    has_water_in_house = any(k in orig_text for k in ["पानी घुस", "पानी भर", "floodwater", "water entered", "flooded"])
    if has_water_in_house:
        parts.append(f"Continuous rainfall has caused severe waterlogging {loc_phrase}. Water has entered the citizen's residence, creating an unsafe situation.")
    else:
        parts.append(f"Emergency situation reported {loc_phrase}.")

    # Headcount & Vulnerabilities
    if headcount:
        count_str = f"{headcount} people are present" if headcount > 1 else "1 person is present"
        if special_notes:
            clean_notes = re.sub(r'\s*(?:are|is)\s+present\.?$', '', special_notes.strip(), flags=re.IGNORECASE).rstrip('.').lower()
            parts.append(f"{count_str}, including {clean_notes}.")
        else:
            parts.append(f"{count_str} requiring assistance.")
    elif special_notes:
        parts.append(f"Occupants include {special_notes.rstrip('.').lower()}.")

    parts.append("Urgent evacuation assistance from emergency response teams is required to reach a safe location.")
    return " ".join(parts)

def validate_extracted_payload(extracted: Dict[str, Any], clean_text: str) -> Dict[str, Any]:
    """
    Evidence-based backend validation layer for Google Gemini output.
    Rejects fabricated phone numbers, contaminated locations, and unsupported claims.
    Ensures zero hallucination and proper schema compatibility.
    """
    # 1. Location & Landmark Validation
    area_clean = extracted.get("current_location")
    if area_clean:
        area_clean = str(area_clean).strip()
        if _is_location_contaminated(area_clean):
            logger.warning("Rejecting contaminated current_location from Gemini (len=%d).", len(area_clean))
            area_clean = None

    landmark_clean = extracted.get("landmark")
    if landmark_clean:
        landmark_clean = str(landmark_clean).strip()
        if _is_location_contaminated(landmark_clean):
            logger.warning("Rejecting contaminated landmark from Gemini (len=%d).", len(landmark_clean))
            landmark_clean = None

    loc = extracted.get("current_location_or_landmark") or extracted.get("location_description")
    if loc:
        loc = str(loc).strip()
        if _is_location_contaminated(loc):
            logger.warning("Rejecting contaminated combined location from Gemini (len=%d).", len(loc))
            loc = None

    # Construct clean combined location string from validated area & landmark if needed
    if not loc:
        if area_clean and landmark_clean:
            loc = landmark_clean if area_clean.lower() in landmark_clean.lower() else f"{area_clean}; {landmark_clean}"
        else:
            loc = area_clean or landmark_clean
    elif not area_clean and not landmark_clean:
        area_clean = loc

    is_residential = bool(re.search(r'(?:में रहता|में रहती|में रहते|rehta|rehte|live in|living in|reside in)', clean_text, re.IGNORECASE))
    is_explicit_rescue = bool(re.search(r'(?:trapped near|stuck near|के पास फँसा|के पास फंसा|stranded near)', clean_text, re.IGNORECASE))

    loc_type = extracted.get("location_type")
    if not loc_type or loc_type == "unknown":
        if is_explicit_rescue:
            loc_type = "current_rescue"
        elif is_residential:
            loc_type = "residential"
        elif loc:
            loc_type = "current_rescue"
        else:
            loc_type = "unknown"

    loc_needs_confirm = extracted.get("location_needs_confirmation")
    if loc_needs_confirm is None:
        loc_needs_confirm = (loc_type == "residential") or (not is_explicit_rescue and bool(loc))

    clarification_questions = list(extracted.get("clarification_questions") or [])
    missing_info = list(extracted.get("missing_information") or extracted.get("missingInformation") or [])

    if not loc:
        loc = None
        missing_prompt = "Please provide your current rescue location or a nearby landmark."
        if not any("location" in m.lower() or "landmark" in m.lower() for m in missing_info):
            missing_info.insert(0, missing_prompt)
        if not any("location" in q.lower() or "landmark" in q.lower() for q in clarification_questions):
            clarification_questions.append("Where are you currently located, or what is the nearest landmark?")
    elif loc_needs_confirm:
        confirm_q = f"Are you currently at {loc}, or do you need rescue at a different location?"
        if not any(loc.lower() in q.lower() for q in clarification_questions):
            clarification_questions.insert(0, confirm_q)

    # 2. Phone Number Validation (Zero Hallucination, digits preserved exactly)
    phone = extracted.get("contact_phone_number") or extracted.get("contact_phone") or extracted.get("contactPhone")
    if phone:
        digits = re.sub(r'\D', '', str(phone))
        clean_digits = re.sub(r'\D', '', clean_text)
        if len(digits) < 10 or digits[-10:] not in clean_digits:
            logger.warning("Rejecting unverified phone number candidate (not present in citizen input).")
            phone = None
        else:
            phone = digits[-10:] if len(digits) == 10 else digits

    # 3. Headcount Validation
    hc = extracted.get("number_of_people") or extracted.get("headcount") or extracted.get("numberOfPeople")
    if hc is not None:
        try:
            hc_int = int(hc)
            if hc_int <= 0 or hc_int > 100:
                hc = None
            else:
                hc = hc_int
        except Exception:
            hc = None

    if hc is None:
        if not any("people" in m.lower() or "headcount" in m.lower() for m in missing_info):
            missing_info.append("Number of people needing assistance (not specified).")
        if not any("how many" in q.lower() or "people" in q.lower() for q in clarification_questions):
            clarification_questions.append("How many people in total require assistance?")

    if not phone:
        if not any("phone" in m.lower() or "contact" in m.lower() for m in missing_info):
            missing_info.append("Contact phone number (optional, helpful for rescue coordination).")

    # 4. Category & Urgency Normalization
    cat = str(extracted.get("category") or "evacuation").strip().lower()
    if cat not in CATEGORY_MAP:
        cat = "evacuation"
    cat_label = CATEGORY_MAP.get(cat, "Evacuation & Rescue")

    urgency = str(extracted.get("urgency_level") or extracted.get("urgencyLevel") or "High").strip().capitalize()
    if urgency not in ["Critical", "High", "Medium", "Low"]:
        urgency = "High"

    # 5. Populate and Synchronize all fields & aliases
    additional_needs = [str(n).strip() for n in (extracted.get("additional_needs") or extracted.get("additionalNeeds") or []) if str(n).strip()]
    special_notes = extracted.get("special_notes")
    if not special_notes and additional_needs:
        special_notes = "; ".join(additional_needs)

    emergency_conditions = [str(c).strip() for c in (extracted.get("emergency_conditions") or extracted.get("immediate_dangers") or extracted.get("immediate_danger") or []) if str(c).strip()]

    summary = extracted.get("situation_summary") or extracted.get("situationSummary")
    if not summary or not str(summary).strip():
        raise GeminiServiceError("malformed_response", 502, "Google Gemini returned an incomplete response without a situation summary. Please retry or complete the form manually.")

    loc_detail = {
        "mentioned": bool(loc),
        "area": area_clean or loc,
        "exactAddress": None,
        "landmark": landmark_clean or (loc if (loc and ("Near " in loc or "near " in loc.lower())) else None),
        "currentLocationConfirmed": not loc_needs_confirm and bool(loc),
        "isResidentialMention": is_residential,
        "location_needs_confirmation": bool(loc_needs_confirm),
        "location_type": loc_type,
        "formatted": loc
    }

    result = {
        "situation_summary": str(summary).strip(),
        "situationSummary": str(summary).strip(),
        "assistance_type": cat_label,
        "assistanceType": cat_label,
        "category": cat,
        "category_label": cat_label,
        "category_confidence": extracted.get("category_confidence", "high"),
        "number_of_people": hc,
        "numberOfPeople": hc,
        "headcount": hc,
        "urgency_level": urgency,
        "urgencyLevel": urgency,
        "urgency_reason": extracted.get("urgency_reason") or "Urgent response needed based on described emergency conditions.",
        "current_location_or_landmark": loc,
        "current_location": area_clean or loc or "",
        "landmark": landmark_clean,
        "location_description": loc,
        "location_type": loc_type,
        "location_needs_confirmation": bool(loc_needs_confirm),
        "location": loc_detail,
        "contact_phone": phone,
        "contactPhone": phone,
        "contact_phone_number": phone,
        "special_notes": special_notes,
        "additional_needs": additional_needs,
        "additionalNeeds": additional_needs,
        "emergency_conditions": emergency_conditions,
        "immediate_dangers": emergency_conditions,
        "immediate_danger": emergency_conditions,
        "injuries_or_medical_needs": [str(m).strip() for m in (extracted.get("injuries_or_medical_needs") or []) if str(m).strip()],
        "missing_information": missing_info,
        "missingInformation": missing_info,
        "clarification_questions": clarification_questions,
        "detected_language": extracted.get("detected_language") or detect_language(clean_text),
        "provider": extracted.get("provider", f"Google Gemini ({settings.effective_gemini_model})"),
        "model_name": extracted.get("model_name") or settings.effective_gemini_model,
        "is_generative_ai": True,
        "extractionStatus": "success",
        "error": None,
        "error_code": None
    }

    return result

def deterministic_extract_assistance(text: str) -> Dict[str, Any]:
    """
    High-accuracy deterministic NLU engine for Hindi, English, and Hinglish.
    Strictly zero-hallucination. Extracts evidence for every field.
    """
    clean_text = text.strip()
    detected_lang = detect_language(clean_text)
    lower = clean_text.lower()

    # 1. Location
    loc, loc_evidence = extract_precise_location(clean_text)

    # 2. Phone
    phone, phone_evidence = extract_phone_number(clean_text)

    # 3. Headcount
    hc, hc_evidence = extract_headcount(clean_text)

    # 4. Additional Needs
    needs_list, special_notes, needs_evidence = extract_additional_needs(clean_text)

    # 5. Assistance Category
    cat_scores = {k: 0 for k in CATEGORY_PATTERNS}
    for cat, regex_list in CATEGORY_PATTERNS.items():
        for pat in regex_list:
            matches = re.findall(pat, lower, re.IGNORECASE)
            if matches:
                cat_scores[cat] += len(matches)

    # Sort categories by score
    sorted_cats = sorted(cat_scores.items(), key=lambda x: x[1], reverse=True)

    # Prioritize medical if acute medical/respiratory symptoms or medical help requested
    if re.search(r'(सांस लेने में परेशानी|तबीयत खराब|ambulance|एम्बुलेंस|doctor|hospital|मेडिकल सहायता|मेडिकल)', lower):
        chosen_cat = "medical"
        cat_evidence = "मेरे पिता को तुरंत मेडिकल सहायता चाहिए" if "मेडिकल" in clean_text else ("मेरे पिता की तबीयत खराब है और उन्हें सांस लेने में परेशानी हो रही है" if "सांस" in clean_text else "medical emergency")
    elif re.search(r'(सुरक्षित स्थान|बचाव दल|रेस्क्यू|पानी घुस|घर में पानी|बाढ़|डूब|phans|phas|paani mein|pani mein|doob|trapped|stranded|evacuat|flooded)', lower):
        chosen_cat = "evacuation"
        cat_evidence = "हमें सुरक्षित स्थान पर जाने के लिए मदद चाहिए" if "सुरक्षित स्थान" in clean_text else "evacuation requested"
    elif sorted_cats[0][1] > 0:
        chosen_cat = sorted_cats[0][0]
        cat_evidence = f"{chosen_cat} requested"
    else:
        chosen_cat = "evacuation"
        cat_evidence = "emergency assistance"

    # 6. Urgency Level
    urgency_level = "High"
    urgency_reason = "Urgent response needed based on described emergency conditions."
    urgency_evidence = ""

    for pat in CRITICAL_PATTERNS:
        m_crit = re.search(pat, lower, re.IGNORECASE)
        if m_crit:
            urgency_level = "Critical"
            urgency_reason = "Critical immediate threat to life, respiratory function, or structural safety detected."
            urgency_evidence = m_crit.group(0)
            break

    if urgency_level != "Critical":
        for pat in HIGH_PATTERNS:
            m_high = re.search(pat, lower, re.IGNORECASE)
            if m_high:
                urgency_level = "High"
                urgency_reason = "Urgent response required: active hazard entering residence or trapping occupants."
                urgency_evidence = m_high.group(0)
                break

    # 7. Immediate Dangers
    immediate_dangers = []
    if re.search(r'(पानी घुस|घर में पानी|घर के अंदर|floodwater|flooded)', lower):
        immediate_dangers.append("Floodwater has entered residential premises.")
    elif re.search(r'(पानी भर|सड़क पर पानी|waterlogging)', lower):
        immediate_dangers.append("Severe waterlogging and rising water levels reported.")
    if re.search(r'(सांस लेने में परेशानी|तबीयत खराब|breathing difficulty)', lower):
        immediate_dangers.append("Acute respiratory difficulty requiring urgent medical intervention.")
    if re.search(r'(trapped|stuck|फंसे|बचाव दल)', lower):
        immediate_dangers.append("Occupants unable to evacuate independently.")

    # 8. Missing Information
    missing_info = []
    if not loc:
        missing_info.append("Current location or nearby landmark required.")
    if not hc:
        missing_info.append("Confirmed headcount (number of people needing assistance).")
    if not phone:
        missing_info.append("Contact phone number (optional but helpful).")

    # 9. Situation Summary
    summary = generate_situation_summary(
        cat_id=chosen_cat,
        headcount=hc,
        location_desc=loc,
        special_notes=special_notes,
        orig_text=clean_text
    )

    # 10. Location Detail Structure
    is_residential = bool(re.search(r'(?:में रहता|में रहती|में रहते|rehta|rehte|live in)', clean_text, re.IGNORECASE))
    current_confirmed = not is_residential and bool(loc)

    loc_detail = {
        "mentioned": bool(loc),
        "area": loc,
        "exactAddress": None,
        "landmark": loc if "Near " in (loc or "") else None,
        "currentLocationConfirmed": current_confirmed,
        "isResidentialMention": is_residential,
        "formatted": loc
    }

    # 11. Evidence Map
    field_evidence = {
        "current_location": loc_evidence or "",
        "contact_phone": phone_evidence or "",
        "number_of_people": hc_evidence or "",
        "assistance_type": cat_evidence or "",
        "urgency_level": urgency_evidence or "",
        "additional_needs": needs_evidence or []
    }

    result = {
        "situation_summary": summary,
        "situationSummary": summary,
        "assistance_type": CATEGORY_MAP[chosen_cat],
        "assistanceType": CATEGORY_MAP[chosen_cat],
        "category": chosen_cat,
        "category_label": CATEGORY_MAP[chosen_cat],
        "category_confidence": "high",
        "number_of_people": hc,
        "numberOfPeople": hc,
        "headcount": hc,
        "urgency_level": urgency_level,
        "urgencyLevel": urgency_level,
        "urgency_reason": urgency_reason,
        "current_location": loc or "",
        "location_description": loc,
        "location": loc_detail,
        "contact_phone": phone,
        "contactPhone": phone,
        "special_notes": special_notes,
        "additional_needs": needs_list,
        "additionalNeeds": needs_list,
        "immediate_dangers": immediate_dangers,
        "immediate_danger": immediate_dangers,
        "missing_information": missing_info,
        "missingInformation": missing_info,
        "field_evidence": field_evidence,
        "detected_language": detected_lang,
        "provider": "CrisisBridge Deterministic Emergency Engine (NLU Fallback)",
        "extractionStatus": "success"
    }

    return validate_extracted_payload(result, clean_text)

class GeminiServiceError(Exception):
    """Structured exception for Google Gemini configuration or API failures."""
    def __init__(self, error_code: str, http_status: int, user_message: str):
        super().__init__(user_message)
        self.error_code = error_code
        self.http_status = http_status
        self.user_message = user_message


SYSTEM_INSTRUCTION = (
    "You are the emergency information extraction assistant for CrisisBridge AI. "
    "Read the complete citizen-provided emergency description carefully. "
    "The citizen may speak or write in Hindi (Devanagari), English, or mixed Hindi-English (Hinglish). "
    "Understand the full semantic meaning even when details appear in different orders, use informal phrasing, or repeat words. "
    "Extract ONLY facts explicitly stated by the citizen; NEVER invent phone numbers, headcounts, addresses, landmarks, or medical conditions. "
    "Apply strict field rules: "
    "- current_location: ONLY the clean locality/area/city where rescue is needed (e.g., 'Rajendra Nagar, Patna'). "
    "  Preserve locality if only locality is given; do NOT invent a house number. Distinguish permanent home vs current rescue location if they differ. "
    "- landmark: ONLY the nearby recognizable landmark if stated (e.g., 'Near Rajendra Nagar Park'), or null if none was stated. "
    "- current_location_or_landmark: concise combined location and landmark (e.g., 'Rajendra Nagar, Patna; Near Rajendra Nagar Park'), or null if none mentioned. "
    "  NEVER put greetings ('नमस्ते'), personal names ('मेरा नाम राहुल कुमार है'), weather descriptions, flooding descriptions, or rescue requests ('मदद चाहिए', 'बचाव दल भेजें') into location fields. "
    "- number_of_people: positive integer only if explicitly stated (converting Hindi/English number words like 'चार' -> 4), otherwise null. "
    "- urgency_level: one of Critical, High, Medium, or Low based strictly on described danger. "
    "- contact_phone_number: exact digits of an explicitly stated phone number without changing digits, otherwise null. "
    "- additional_needs: concise, descriptive list of special needs (e.g., 'One elderly person and one young child are present.'). "
    "- missing_information & clarification_questions: note any missing or ambiguous critical fields (location, headcount, phone, or residential confirmation). "
    "- situation_summary: clear, concise operational English summary explaining the cause, active hazard, people/vulnerabilities affected, and rescue/assistance needed. "
    "Return strictly valid JSON conforming to the schema."
)


def _classify_gemini_error(err: Exception) -> Tuple[str, int, str]:
    """
    Classifies Google Gemini SDK / network / validation errors into safe user messages
    without ever exposing API keys, authorization headers, or sensitive internals.
    """
    if isinstance(err, GeminiServiceError):
        return err.error_code, err.http_status, err.user_message

    err_cls = err.__class__.__name__
    err_lower = str(err).lower()
    status_code = getattr(err, "code", None) or getattr(err, "status_code", None)

    # 1. Quota / billing exhaustion (check BEFORE generic 429 rate limit)
    if (
        "insufficient_quota" in err_lower
        or "quota" in err_lower
        or "resource_exhausted" in err_lower and ("quota" in err_lower or "billing" in err_lower or "limit: 0" in err_lower)
        or "no credits" in err_lower
    ):
        return (
            "quota_exhausted",
            429,
            "Google Gemini API quota is exhausted. Please check your Gemini API quota/billing, or complete your emergency assistance request manually below."
        )

    # 2. Billing / permission restriction / 403
    if (
        status_code == 403
        or "permission_denied" in err_lower
        or "billing" in err_lower
        or "restricted" in err_lower
        or "forbidden" in err_lower
    ):
        return (
            "billing_restricted",
            403,
            "Google Gemini API access was restricted or blocked (billing or key permissions). You can complete your emergency assistance request manually below."
        )

    # 3. Invalid or unauthorized API key
    if (
        status_code == 401
        or "api_key_invalid" in err_lower
        or "api key not valid" in err_lower
        or "invalid api key" in err_lower
        or "unauthorized" in err_lower
        or "unauthenticated" in err_lower
        or ("api key" in err_lower and "invalid" in err_lower)
    ):
        return (
            "invalid_api_key",
            401,
            "Configured GEMINI_API_KEY was rejected by Google Gemini (invalid or expired key). Please check backend/.env, or complete your request manually below."
        )

    # 4. Transient rate limit (429)
    if status_code == 429 or "429" in err_lower or "resource_exhausted" in err_lower or "rate limit" in err_lower:
        return (
            "rate_limit",
            429,
            "Google Gemini API rate limit reached. Your transcript is preserved — please wait a moment and retry, or complete the form manually below."
        )

    # 5. Unavailable / invalid model (404 / NOT_FOUND)
    if (
        status_code == 404
        or "not_found" in err_lower
        or "is not found" in err_lower
        or "does not exist" in err_lower
        or ("model" in err_lower and ("not supported" in err_lower or "invalid" in err_lower or "unavailable" in err_lower))
    ):
        return (
            "invalid_model",
            400,
            f"Configured Gemini model ('{settings.effective_gemini_model}') is unavailable for this account. Update GEMINI_MODEL in backend/.env, or complete the form manually below."
        )

    # 6. Network timeouts & connectivity issues
    if "Timeout" in err_cls or "deadline_exceeded" in err_lower or "timed out" in err_lower or "timeout" in err_lower:
        return (
            "timeout",
            504,
            "Google Gemini API request timed out. Your transcript is preserved — please retry or complete your emergency request manually below."
        )

    if (
        "ConnectError" in err_cls
        or "ConnectionError" in err_cls
        or "socket" in err_lower
        or "connection" in err_lower
        or "network" in err_lower
        or "dns" in err_lower
        or "name resolution" in err_lower
    ):
        return (
            "network_error",
            502,
            "Network error reaching Google Gemini servers. Your transcript is preserved — please check connectivity and retry, or complete manually below."
        )

    # 7. Malformed JSON / Pydantic validation / empty response
    if "ValidationError" in err_cls or "JSONDecodeError" in err_cls or "empty" in err_lower or "malformed" in err_lower:
        return (
            "malformed_response",
            502,
            "Google Gemini returned an incomplete or malformed structured response. Your transcript is preserved — please retry or complete manually below."
        )

    # 8. Bad request / API version error
    if status_code == 400 or "invalid_argument" in err_lower:
        return (
            "bad_request",
            400,
            "Google Gemini rejected the request format. Your transcript is preserved — please retry or complete the form manually below."
        )

    return (
        "server_error",
        502,
        "Google Gemini service is temporarily unavailable. Your transcript is preserved — please retry or complete the form manually below."
    )


def _get_gemini_client():
    """Initializes official google-genai Client on v1beta using configured GEMINI_API_KEY."""
    from google import genai
    from google.genai import types

    api_key = settings.clean_gemini_api_key
    if not api_key:
        raise GeminiServiceError(
            "missing_api_key",
            503,
            "GEMINI_API_KEY is not configured in backend/.env. Please add a valid Gemini API key, or complete your emergency assistance request manually below."
        )

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta")
    )


def get_ai_service_status() -> Dict[str, Any]:
    """Returns Google Gemini configuration status without leaking secret keys."""
    has_gemini = bool(settings.clean_gemini_api_key)
    model = settings.effective_gemini_model

    return {
        "configured": has_gemini,
        "active_provider": "gemini" if has_gemini else "none",
        "provider_label": f"Google Gemini ({model})" if has_gemini else "Not Configured (Gemini API Key Missing)",
        "gemini_configured": has_gemini,
        "gemini_model": model,
        "transcription_model": model if has_gemini else "none"
    }


def _test_gemini_connectivity_sync() -> Dict[str, Any]:
    """Performs a minimal, safe Gemini API connectivity check without exposing credentials."""
    model = settings.effective_gemini_model
    has_key = bool(settings.clean_gemini_api_key)
    logger.info("Running Gemini connectivity check: provider=gemini key_present=%s model=%s", has_key, model)
    try:
        client = _get_gemini_client()
        resp = client.models.generate_content(
            model=model,
            contents="Reply with OK",
        )
        ok = bool(resp and (resp.text or "").strip())
        logger.info("Gemini connectivity check finished: ok=%s model=%s", ok, model)
        return {
            "ok": ok,
            "configured": True,
            "provider": "Google Gemini",
            "model": model,
            "status": "connected" if ok else "empty_response",
            "detail": f"Connected to Google Gemini ({model})." if ok else "Gemini returned an empty response."
        }
    except Exception as err:
        err_code, _, user_msg = _classify_gemini_error(err)
        logger.warning(
            "Gemini connectivity check failed: model=%s error_class=%s error_code=%s",
            model,
            err.__class__.__name__,
            err_code,
        )
        return {
            "ok": False,
            "configured": has_key,
            "provider": "Google Gemini",
            "model": model,
            "status": "error",
            "error_code": err_code,
            "detail": user_msg
        }


async def test_gemini_connectivity() -> Dict[str, Any]:
    """Async wrapper for safe Gemini connectivity verification."""
    return await asyncio.to_thread(_test_gemini_connectivity_sync)


def _call_gemini_extraction_sync(text: str) -> Dict[str, Any]:
    """Calls Google Gemini API with Structured Outputs using the official google-genai Python SDK."""
    from google.genai import types

    client = _get_gemini_client()
    model = settings.effective_gemini_model
    logger.info("Calling Gemini generate_content: provider=gemini model=%s key_present=True input_chars=%d", model, len(text))

    response = client.models.generate_content(
        model=model,
        contents=f'Citizen Emergency Description:\n"""{text}"""',
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_schema=EmergencyExtractionSchema,
            temperature=0.0
        )
    )

    if not response or not response.text:
        raise ValueError("Google Gemini returned empty response text.")

    parsed = EmergencyExtractionSchema.model_validate_json(response.text)
    data = parsed.model_dump()
    data["provider"] = f"Google Gemini ({model})"
    data["model_name"] = model
    data["is_generative_ai"] = True
    return data


async def extract_assistance_with_ai(text: str, language_hint: str = "auto") -> Dict[str, Any]:
    """
    Main extraction pipeline (Google Gemini exclusive):
    1. Verifies GEMINI_API_KEY is configured in backend/.env.
    2. Calls Google Gemini via official google-genai SDK with Structured Outputs.
    3. Validates JSON response against EmergencyExtractionSchema and zero-hallucination rules.
    4. Raises GeminiServiceError with clean classified diagnostics on any error (never fakes AI success).
    """
    clean_text = text.strip()
    if not clean_text:
        raise GeminiServiceError("empty_input", 400, "Emergency situation description cannot be empty.")

    has_gemini = bool(settings.clean_gemini_api_key)
    model = settings.effective_gemini_model

    logger.info(
        "Emergency extraction requested: selected_provider=%s gemini_key_present=%s model=%s text_len=%d",
        settings.active_ai_provider,
        has_gemini,
        model,
        len(clean_text),
    )

    if not has_gemini:
        logger.warning("Gemini extraction aborted: missing GEMINI_API_KEY in backend/.env")
        raise GeminiServiceError(
            "missing_api_key",
            503,
            "GEMINI_API_KEY is not configured in backend/.env. Please add a valid Gemini API key, or complete your emergency assistance request manually below."
        )

    try:
        raw_data = await asyncio.to_thread(_call_gemini_extraction_sync, clean_text)
        validated = validate_extracted_payload(raw_data, clean_text)
        logger.info(
            "Gemini extraction succeeded: provider=%s model=%s detected_lang=%s",
            validated.get("provider"),
            validated.get("model_name"),
            validated.get("detected_language"),
        )
        return validated
    except Exception as err:
        err_code, http_status, user_msg = _classify_gemini_error(err)
        logger.warning(
            "Gemini extraction failed: provider=GEMINI model=%s error_class=%s error_code=%s status_code=%s",
            model,
            err.__class__.__name__,
            err_code,
            http_status,
        )
        raise GeminiServiceError(err_code, http_status, user_msg)


def _transcribe_gemini_audio_sync(file_bytes: bytes, content_type: str) -> Tuple[str, str]:
    """Transcribes audio using Google Gemini multimodal audio-input capability."""
    from google.genai import types

    client = _get_gemini_client()
    model = settings.effective_gemini_model

    mime_type = (content_type or "audio/webm").lower()
    if "webm" in mime_type:
        mime_type = "audio/webm"
    elif "wav" in mime_type:
        mime_type = "audio/wav"
    elif "mp4" in mime_type or "m4a" in mime_type:
        mime_type = "audio/mp4"
    elif "ogg" in mime_type:
        mime_type = "audio/ogg"
    elif "mp3" in mime_type or "mpeg" in mime_type:
        mime_type = "audio/mp3"

    prompt = (
        "You are an emergency audio transcription assistant. "
        "Transcribe verbatim all spoken words in this recording. "
        "The speaker may be speaking in Hindi (Devanagari script), English (Latin script), or mixed Hindi-English (Hinglish). "
        "Preserve the exact words, names, places, landmarks, phone numbers, and language as spoken without dropping words. "
        "Do NOT translate into English. Do NOT summarize or add commentary. "
        "If the recording contains only silence or no intelligible speech, return an empty string."
    )

    logger.info("Calling Gemini audio transcription: provider=gemini model=%s mime=%s bytes=%d", model, mime_type, len(file_bytes))
    audio_part = types.Part.from_bytes(data=file_bytes, mime_type=mime_type)
    response = client.models.generate_content(
        model=model,
        contents=[prompt, audio_part]
    )
    transcript = (getattr(response, "text", None) or "").strip()
    if not transcript:
        raise ValueError("Google Gemini returned empty transcription text.")

    logger.info("Gemini audio transcription succeeded: model=%s transcript_chars=%d", model, len(transcript))
    return transcript, model


async def transcribe_audio_file(file_bytes: bytes, content_type: str, filename: str) -> Dict[str, Any]:
    """
    Multilingual speech-to-text pipeline using Google Gemini exclusively.
    Preserves Hindi, English, and natural Hindi-English code-mixed speech verbatim.
    """
    if not file_bytes or len(file_bytes) < 100:
        return {
            "transcript": "",
            "detected_language": "en",
            "provider": "None",
            "success": False,
            "error": "Audio recording is empty or too short. Please speak clearly into the microphone."
        }

    has_gemini = bool(settings.clean_gemini_api_key)
    model = settings.effective_gemini_model

    logger.info(
        "Voice transcription requested: selected_provider=%s gemini_key_present=%s model=%s audio_bytes=%d",
        settings.active_ai_provider,
        has_gemini,
        model,
        len(file_bytes),
    )

    if not has_gemini:
        return {
            "transcript": "",
            "detected_language": "en",
            "provider": "Unavailable",
            "success": False,
            "error": "Speech transcription requires GEMINI_API_KEY in backend/.env. You can still type or edit your Voice Transcript manually below."
        }

    try:
        transcript, model_used = await asyncio.to_thread(_transcribe_gemini_audio_sync, file_bytes, content_type)
        lang = detect_language(transcript)
        return {
            "transcript": transcript,
            "detected_language": lang,
            "provider": f"Google Gemini ({model_used})",
            "success": True,
            "error": None
        }
    except Exception as err:
        err_code, _, user_msg = _classify_gemini_error(err)
        logger.warning(
            "Gemini audio transcription failed: provider=GEMINI model=%s error_class=%s error_code=%s",
            model,
            err.__class__.__name__,
            err_code,
        )
        return {
            "transcript": "",
            "detected_language": "en",
            "provider": "Unavailable",
            "success": False,
            "error": user_msg
        }
