from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime

class AssistanceRequestCreate(BaseModel):
    warning_id: Optional[int] = None
    response_zone_id: Optional[int] = None
    category: str # evacuation, medical, shelter, food_water, special_needs, other
    urgency_level: str = "High" # Critical, High, Medium
    headcount: int = 1
    location_description: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    contact_phone: Optional[str] = None
    special_notes: Optional[str] = None

    # Generative AI Emergency Understanding
    original_description: Optional[str] = None
    voice_transcript: Optional[str] = None
    detected_language: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_extracted_data: Optional[str] = None
    ai_reviewed: Optional[bool] = False
    ai_processing_status: Optional[str] = None

    @field_validator("location_description")
    @classmethod
    def validate_location(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Location description is required and cannot be blank.")
        return v.strip()

    @field_validator("headcount")
    @classmethod
    def validate_headcount(cls, v: int) -> int:
        if v < 1:
            raise ValueError("Number of people must be at least 1.")
        return v

    @field_validator("urgency_level")
    @classmethod
    def validate_urgency(cls, v: str) -> str:
        valid_levels = {"Critical", "High", "Medium", "Low"}
        if v and v.capitalize() in valid_levels:
            return v.capitalize()
        return "High"

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        valid_cats = {"evacuation", "medical", "shelter", "food_water", "special_needs", "other"}
        v_clean = v.strip().lower() if v else "other"
        if v_clean in valid_cats:
            return v_clean
        return "other"

class AssistanceRequestUpdate(BaseModel):
    status: Optional[str] = None # Pending, Acknowledged, Dispatched, Resolved
    dispatched_unit_notes: Optional[str] = None

class AssistanceDispatch(BaseModel):
    dispatched_unit_notes: Optional[str] = "Disaster Quick Response Unit"

class AssistanceVerifyArrival(BaseModel):
    assistance_arrived: bool # True = Arrived, False = Not yet arrived / Still waiting
    citizen_feedback_notes: Optional[str] = None

class AssistanceResolve(BaseModel):
    resolution_notes: Optional[str] = None

class AssistanceFeedbackReview(BaseModel):
    review_status: str
    review_notes: Optional[str] = None

    @field_validator("review_status")
    @classmethod
    def validate_review_status(cls, value: str) -> str:
        allowed = {
            "Arrival Confirmed - Awaiting Authority Review",
            "Reviewed - Citizen Arrival Confirmed",
            "Urgent Follow-up Required - Citizen Reports Team Not Arrived",
            "Reviewed - Follow-up Action Taken"
        }
        if value not in allowed:
            raise ValueError("Invalid assistance feedback review status.")
        return value

class AssistanceRequestOut(BaseModel):
    id: int
    warning_id: int
    response_zone_id: Optional[int] = None
    user_id: Optional[int] = None
    category: str
    urgency_level: str
    headcount: int
    location_description: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    contact_phone: Optional[str] = None
    special_notes: Optional[str] = None
    status: str
    
    # Acknowledgement
    acknowledged_by_id: Optional[int] = None
    acknowledged_at: Optional[datetime] = None
    
    # Dispatch
    dispatched_by_id: Optional[int] = None
    dispatched_at: Optional[datetime] = None
    dispatched_unit_notes: Optional[str] = None
    
    # Citizen Verification
    citizen_verification_status: Optional[str] = None
    citizen_verified_at: Optional[datetime] = None
    citizen_verification_notes: Optional[str] = None
    authority_feedback_review_status: Optional[str] = None
    authority_feedback_reviewed_by_id: Optional[int] = None
    authority_feedback_reviewed_at: Optional[datetime] = None
    authority_feedback_review_notes: Optional[str] = None
    
    # Resolution
    resolved_by_id: Optional[int] = None
    resolved_at: Optional[datetime] = None
    resolution_notes: Optional[str] = None
    
    # Additional Context
    user_full_name: Optional[str] = None
    warning_title: Optional[str] = None
    zone_name: Optional[str] = None

    # Generative AI Emergency Understanding
    original_description: Optional[str] = None
    voice_transcript: Optional[str] = None
    detected_language: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_extracted_data: Optional[str] = None
    ai_reviewed: Optional[bool] = False
    ai_processing_status: Optional[str] = None
    
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime

class LocationDetail(BaseModel):
    mentioned: bool = False
    area: Optional[str] = None
    exactAddress: Optional[str] = None
    landmark: Optional[str] = None
    currentLocationConfirmed: bool = False
    isResidentialMention: bool = False
    location_needs_confirmation: bool = False
    location_type: Optional[str] = "unknown"
    formatted: Optional[str] = None

class EmergencyExtractionSchema(BaseModel):
    """
    Standard schema for Structured Outputs with Google Gemini.
    Zero hallucination policy: null or empty list for missing details.
    """
    situation_summary: str = Field(
        description="A clear, concise explanation in English of what happened, who is affected, and what assistance is required."
    )
    assistance_type: Literal[
        "Evacuation & Rescue",
        "Medical Emergency",
        "Shelter Placement",
        "Food & Clean Water",
        "Elderly / Special Needs"
    ] = Field(
        description="The primary type of emergency assistance needed."
    )
    category: Literal["evacuation", "medical", "shelter", "food_water", "special_needs"] = Field(
        description="Category machine key: evacuation, medical, shelter, food_water, or special_needs."
    )
    number_of_people: Optional[int] = Field(
        default=None,
        description="Total headcount of people needing help as a positive integer. Set to null if not explicitly mentioned."
    )
    urgency_level: Literal["Low", "Medium", "High", "Critical"] = Field(
        description="Urgency level based on active hazard, life safety, and medical status."
    )
    urgency_reason: Optional[str] = Field(
        default=None,
        description="Brief justification for the urgency rating based strictly on described conditions."
    )
    current_location: Optional[str] = Field(
        default=None,
        description="ONLY the clean locality/area/city where rescue is needed (e.g., 'Rajendra Nagar, Patna'). Exclude greetings, names, weather descriptions, and help requests. Return null if not mentioned."
    )
    landmark: Optional[str] = Field(
        default=None,
        description="ONLY the nearby recognizable landmark if stated (e.g., 'Near Rajendra Nagar Park'). Do NOT invent a landmark if none was stated."
    )
    current_location_or_landmark: Optional[str] = Field(
        default=None,
        description="Combined clean locality and landmark (e.g., 'Rajendra Nagar, Patna; Near Rajendra Nagar Park'). Return null if neither was mentioned."
    )
    location_type: Literal["residential", "current_rescue", "unknown"] = Field(
        default="unknown",
        description="residential if citizen only stated where they reside; current_rescue if stated where they are currently trapped/stranded; unknown if unclear or absent."
    )
    location_needs_confirmation: bool = Field(
        default=False,
        description="True if location is residential or requires confirmation from citizen; False if explicitly confirmed current emergency site."
    )
    contact_phone_number: Optional[str] = Field(
        default=None,
        description="10-digit phone number if explicitly provided by citizen. Return null if not stated."
    )
    additional_needs: List[str] = Field(
        default_factory=list,
        description="Special needs mentioned: elderly, infants, children, pregnant individuals, limited mobility, disability, medical needs, oxygen, etc."
    )
    emergency_conditions: List[str] = Field(
        default_factory=list,
        description="Reported hazard conditions: rising floodwater, water inside house, trapped on roof, road blocked, breathing difficulty, etc."
    )
    injuries_or_medical_needs: List[str] = Field(
        default_factory=list,
        description="Reported injuries, acute medical symptoms, or essential medications needed."
    )
    missing_information: List[str] = Field(
        default_factory=list,
        description="Important details the citizen should provide before submitting (e.g. exact landmark, headcount, phone number)."
    )
    clarification_questions: List[str] = Field(
        default_factory=list,
        description="Targeted clarification questions to show the citizen."
    )
    detected_language: Literal["hi", "en", "mixed"] = Field(
        default="en",
        description="Language of citizen description: hi (Hindi), en (English), mixed (Hindi-English / Hinglish)."
    )

class AssistanceUnderstandingRequest(BaseModel):
    text: str
    language_hint: Optional[str] = "auto" # en, hi, mixed, auto

class AssistanceUnderstandingResponse(BaseModel):
    situation_summary: str
    situationSummary: Optional[str] = None
    category: str # evacuation, medical, shelter, food_water, special_needs
    category_label: str
    assistanceType: Optional[str] = None
    assistance_type: Optional[str] = None
    category_confidence: str = "high" # high, medium, low
    headcount: Optional[int] = None
    numberOfPeople: Optional[int] = None
    number_of_people: Optional[int] = None
    urgency_level: str = "High" # Critical, High, Medium, Low
    urgencyLevel: Optional[str] = None
    urgency_reason: Optional[str] = None
    current_location_or_landmark: Optional[str] = None
    location_description: Optional[str] = None
    current_location: Optional[str] = None
    landmark: Optional[str] = None
    location_type: Optional[str] = "unknown"
    location_needs_confirmation: bool = False
    location: Optional[LocationDetail] = None
    contact_phone: Optional[str] = None
    contactPhone: Optional[str] = None
    contact_phone_number: Optional[str] = None
    special_notes: Optional[str] = None
    additional_needs: List[str] = Field(default_factory=list)
    additionalNeeds: List[str] = Field(default_factory=list)
    emergency_conditions: List[str] = Field(default_factory=list)
    immediate_danger: List[str] = Field(default_factory=list)
    immediate_dangers: List[str] = Field(default_factory=list)
    injuries_or_medical_needs: List[str] = Field(default_factory=list)
    missing_information: List[str] = Field(default_factory=list)
    missingInformation: List[str] = Field(default_factory=list)
    clarification_questions: List[str] = Field(default_factory=list)
    field_evidence: Dict[str, Any] = Field(default_factory=dict)
    detected_language: str = "en" # en, hi, mixed
    provider: str = "Google Gemini"
    model_name: Optional[str] = None
    is_generative_ai: bool = False
    extractionStatus: str = "success"
    error: Optional[str] = None
    error_code: Optional[str] = None

class AudioTranscriptionResponse(BaseModel):
    transcript: str
    detected_language: str = "en"
    provider: str = "Browser Speech / Server"
    success: bool = True
    error: Optional[str] = None
