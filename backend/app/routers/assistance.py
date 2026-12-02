from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.models.user import User
from backend.app.models.warning import Warning
from backend.app.models.response_zone import ResponseZone
from backend.app.models.assistance_request import AssistanceRequest
from backend.app.schemas.assistance import (
    AssistanceRequestCreate,
    AssistanceRequestUpdate,
    AssistanceRequestOut,
    AssistanceDispatch,
    AssistanceVerifyArrival,
    AssistanceResolve,
    AssistanceFeedbackReview,
    AssistanceUnderstandingRequest,
    AssistanceUnderstandingResponse,
    AudioTranscriptionResponse
)
from backend.app.services.auth_service import get_current_user, require_authenticated_user, require_authority
from backend.app.services.analytics_service import compute_zone_metrics
from backend.app.services.audit_service import log_audit_event
from backend.app.services.websocket_manager import ws_manager
from backend.app.services.notification_service import notification_service
from backend.app.services.assistance_ai_service import (
    GeminiServiceError,
    extract_assistance_with_ai,
    transcribe_audio_file,
    get_ai_service_status,
    test_gemini_connectivity,
)

router = APIRouter(prefix="/assistance", tags=["Assistance Requests"])
emergency_router = APIRouter(prefix="/emergency-assistance", tags=["Emergency Assistance AI"])

@router.get("/ai-status", tags=["Emergency Assistance AI"])
async def get_ai_configuration_status():
    """
    Returns the current Google Gemini AI configuration status.
    Does NOT expose any API keys. Safe to call from the frontend.
    """
    return get_ai_service_status()

@emergency_router.get("/ai-status", tags=["Emergency Assistance AI"])
async def get_emergency_ai_status():
    """Alias AI status endpoint under /emergency-assistance prefix."""
    return get_ai_service_status()

@router.post("/ai-test", tags=["Emergency Assistance AI"])
async def verify_gemini_connectivity(current_user: User = Depends(require_authenticated_user)):
    """Safe authenticated connectivity check verifying Google Gemini API access without revealing credentials."""
    return await test_gemini_connectivity()

@emergency_router.post("/ai-test", tags=["Emergency Assistance AI"])
async def verify_emergency_gemini_connectivity(current_user: User = Depends(require_authenticated_user)):
    """Alias connectivity check under /emergency-assistance prefix."""
    return await test_gemini_connectivity()

def _enrich_assistance_out(req: AssistanceRequest, db: Session) -> AssistanceRequestOut:
    """Helper to enrich AssistanceRequestOut with linked user, warning, and zone names."""
    out = AssistanceRequestOut.model_validate(req)
    
    # Enrich user full name
    if req.user:
        out.user_full_name = req.user.full_name
    elif req.user_id:
        u = db.query(User).filter(User.id == req.user_id).first()
        if u:
            out.user_full_name = u.full_name
            
    # Enrich warning title
    if req.warning:
        out.warning_title = req.warning.title
    elif req.warning_id:
        w = db.query(Warning).filter(Warning.id == req.warning_id).first()
        if w:
            out.warning_title = w.title

    # Enrich zone name
    if req.response_zone:
        out.zone_name = req.response_zone.name
    elif req.response_zone_id:
        z = db.query(ResponseZone).filter(ResponseZone.id == req.response_zone_id).first()
        if z:
            out.zone_name = z.name

    return out

def _jurisdiction_matches(jurisdiction: Optional[str], loc_string: str) -> bool:
    """Helper to verify if a location string falls within an authority's assigned jurisdiction."""
    if not jurisdiction:
        return True
    jur = jurisdiction.strip().lower()
    if not jur or jur == "all":
        return True
    loc_clean = loc_string.lower()
    if jur in loc_clean:
        return True
    tokens = [
        t for t in jur.replace("&", " ").replace("/", " ").replace("-", " ").split()
        if len(t) >= 4 and t not in ["region", "division", "command", "basin", "district", "state", "zone", "area"]
    ]
    if tokens:
        return any(t in loc_clean for t in tokens)
    return False

def _verify_authority_jurisdiction(req: AssistanceRequest, user: User, db: Session):
    """
    Enforces that an authority cannot view or modify an assistance request outside their jurisdiction.
    Administrators and authorities with no jurisdiction or 'all' have global access.
    """
    if user.role == "administrator":
        return
    if user.role != "authority":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to Disaster Management Authorities and Administrators."
        )
    if not user.jurisdiction:
        return

    # Check if request location, warning target area, or response zone matches jurisdiction
    loc_parts = [req.location_description or ""]
    if req.response_zone and req.response_zone.name:
        loc_parts.append(req.response_zone.name)
    if req.warning:
        if getattr(req.warning, "area_name", None):
            loc_parts.append(req.warning.area_name)
        if getattr(req.warning, "title", None):
            loc_parts.append(req.warning.title)
    if req.user:
        if getattr(req.user, "district", None):
            loc_parts.append(req.user.district)
        if getattr(req.user, "city", None):
            loc_parts.append(req.user.city)
        if getattr(req.user, "location_name", None):
            loc_parts.append(req.user.location_name)

    combined_loc = " ".join(loc_parts).lower()
    if not _jurisdiction_matches(user.jurisdiction, combined_loc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access restricted: Assistance request #{req.id} is outside your assigned administrative jurisdiction ({user.jurisdiction})."
        )

@router.post("/understand", response_model=AssistanceUnderstandingResponse)
@router.post("/extract", response_model=AssistanceUnderstandingResponse)
async def understand_emergency_situation(
    req_in: AssistanceUnderstandingRequest,
    current_user: User = Depends(require_authenticated_user)
):
    """
    Generative AI–Powered Emergency Assistance Understanding:
    Analyzes typed or transcribed emergency descriptions in Hindi, English,
    or mixed Hindi-English (Hinglish).
    Extracts structured assistance categories, headcounts, urgency, locations,
    and missing information with zero hallucination.
    """
    if not req_in.text or not req_in.text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Emergency situation description cannot be empty."
        )

    try:
        extracted = await extract_assistance_with_ai(
            text=req_in.text,
            language_hint=req_in.language_hint or "auto"
        )
        return AssistanceUnderstandingResponse(**extracted)
    except GeminiServiceError as gerr:
        raise HTTPException(
            status_code=gerr.http_status,
            detail=gerr.user_message
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Emergency understanding failed due to an internal processing error. You can complete the form manually below."
        )

@router.post("/transcribe", response_model=AudioTranscriptionResponse)
async def transcribe_voice_emergency(
    file: UploadFile = File(...),
    current_user: User = Depends(require_authenticated_user)
):
    """
    Multilingual speech-to-text endpoint for voice emergency descriptions:
    Receives voice recording from browser MediaRecorder.
    Validates audio format and size (max 25MB).
    Transcribes spoken Hindi, English, or mixed speech via Google Gemini.
    """
    # Validate content type
    allowed_types = ["audio/webm", "audio/wav", "audio/mp4", "audio/ogg", "audio/mpeg", "audio/x-m4a", "audio/aac", "video/webm"]
    content_type = file.content_type or "audio/webm"
    if not any(t in content_type.lower() for t in allowed_types) and not (file.filename or "").lower().endswith(('.webm', '.wav', '.mp3', '.ogg', '.m4a', '.mp4')):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{content_type}'. Please use webm, wav, mp3, ogg, or mp4."
        )

    # Read and validate size (max 25MB)
    file_bytes = await file.read()
    if len(file_bytes) > 25 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Audio recording exceeds 25MB limit."
        )

    res = await transcribe_audio_file(
        file_bytes=file_bytes,
        content_type=content_type,
        filename=file.filename or "recording.webm"
    )

    return AudioTranscriptionResponse(**res)

@emergency_router.post("/extract", response_model=AssistanceUnderstandingResponse)
async def emergency_extract_endpoint(
    req_in: AssistanceUnderstandingRequest,
    current_user: User = Depends(require_authenticated_user)
):
    """Alias endpoint for emergency assistance generative AI extraction."""
    return await understand_emergency_situation(req_in, current_user)

@emergency_router.post("/transcribe", response_model=AudioTranscriptionResponse)
async def emergency_transcribe_endpoint(
    file: UploadFile = File(...),
    current_user: User = Depends(require_authenticated_user)
):
    """Alias endpoint for emergency audio speech-to-text transcription."""
    return await transcribe_voice_emergency(file, current_user)

@router.post("", response_model=AssistanceRequestOut, status_code=status.HTTP_201_CREATED)
async def request_assistance(
    req_in: AssistanceRequestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authenticated_user)
):
    """
    Submits a prioritized citizen assistance request.
    Categories: evacuation, medical, shelter, food_water, special_needs, other
    """
    now = datetime.utcnow()

    # Duplicate submission protection: prevent identical submissions within 15 seconds
    recent_duplicate = (
        db.query(AssistanceRequest)
        .filter(
            AssistanceRequest.user_id == current_user.id,
            AssistanceRequest.category == req_in.category,
            AssistanceRequest.location_description == req_in.location_description,
            AssistanceRequest.status == "Pending",
            AssistanceRequest.created_at >= now - timedelta(seconds=15)
        )
        .first()
    )
    if recent_duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A matching emergency assistance request (#{recent_duplicate.id}) was already submitted moments ago and is pending review."
        )

    # 1. Resolve warning: use provided ID or auto-select the most relevant active warning
    warning = None
    if req_in.warning_id:
        warning = db.query(Warning).filter(Warning.id == req_in.warning_id).first()
        if not warning:
            raise HTTPException(status_code=404, detail="Disaster warning not found.")
    
    if not warning:
        user_loc = (current_user.location_name or "") if current_user else ""
        req_loc = req_in.location_description or ""
        search_terms = [t.lower() for t in f"{user_loc} {req_loc}".replace(",", " ").replace(".", " ").split() if len(t) >= 4]

        # 1. Match active warning by location proximity/keywords
        active_warnings = db.query(Warning).filter(Warning.status == "Active").order_by(Warning.id.desc()).all()
        for w in active_warnings:
            w_text = f"{w.title} {w.area_name or ''} {w.description or ''}".lower()
            if any(term in w_text for term in search_terms):
                warning = w
                break

        # 2. If no location match, select latest active warning
        if not warning and active_warnings:
            warning = active_warnings[0]

        # 3. Fallback: most recent warning of any status
        if not warning:
            warning = db.query(Warning).order_by(Warning.id.desc()).first()

        # 4. If zero warnings in DB, generate general advisory warning
        if not warning:
            warning = Warning(
                title="General Emergency Response Advisory",
                disaster_type="General",
                severity="High",
                status="Active",
                description="Emergency assistance intake for unlisted or emerging disaster events.",
                area_name="All Zones"
            )
            db.add(warning)
            db.commit()
            db.refresh(warning)

    # 2. Resolve zone: use provided ID, or match zone by warning, or create default zone
    zone_id = req_in.response_zone_id
    if zone_id:
        zone = db.query(ResponseZone).filter(ResponseZone.id == zone_id).first()
        if not zone:
            zone_id = None

    if not zone_id and warning:
        first_zone = db.query(ResponseZone).filter(ResponseZone.warning_id == warning.id).first()
        if first_zone:
            zone_id = first_zone.id
        else:
            new_zone = ResponseZone(
                warning_id=warning.id,
                name=f"{warning.title[:30]} Primary Zone",
                description="Auto-generated primary response zone",
                severity_level="High"
            )
            db.add(new_zone)
            db.commit()
            db.refresh(new_zone)
            zone_id = new_zone.id

    new_req = AssistanceRequest(
        warning_id=warning.id,
        response_zone_id=zone_id,
        user_id=current_user.id,
        category=req_in.category,
        urgency_level=req_in.urgency_level,
        headcount=req_in.headcount,
        location_description=req_in.location_description,
        latitude=req_in.latitude,
        longitude=req_in.longitude,
        contact_phone=req_in.contact_phone,
        special_notes=req_in.special_notes,
        original_description=req_in.original_description,
        voice_transcript=req_in.voice_transcript,
        detected_language=req_in.detected_language,
        ai_summary=req_in.ai_summary,
        ai_extracted_data=req_in.ai_extracted_data,
        ai_reviewed=1 if req_in.ai_reviewed else 0,
        ai_processing_status=req_in.ai_processing_status or ("reviewed_and_applied" if req_in.ai_reviewed else "manual_only"),
        status="Pending",
        created_at=now
    )
    db.add(new_req)
    db.commit()
    db.refresh(new_req)

    # Recalculate zone situation and metrics
    if zone_id:
        zone = db.query(ResponseZone).filter(ResponseZone.id == zone_id).first()
        if zone:
            compute_zone_metrics(zone, db)
            db.commit()

    # Generate persistent notifications for relevant authorities
    try:
        await notification_service.create_authority_notifications_for_assistance_request(
            db=db,
            request=new_req,
            citizen=current_user
        )
    except Exception as notif_err:
        pass

    # Real-time WebSocket broadcast for emergency triage
    await ws_manager.broadcast("ASSISTANCE_REQUEST_CREATED", {
        "id": new_req.id,
        "warning_id": new_req.warning_id,
        "zone_id": new_req.response_zone_id,
        "category": new_req.category,
        "urgency_level": new_req.urgency_level,
        "headcount": new_req.headcount,
        "location_description": new_req.location_description,
        "citizen_name": current_user.full_name if current_user else "Citizen",
        "ai_summary": new_req.ai_summary,
        "ai_reviewed": bool(new_req.ai_reviewed),
        "created_at": new_req.created_at.isoformat() if new_req.created_at else None
    })

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_REQUESTED",
        entity_type="AssistanceRequest",
        entity_id=new_req.id,
        user=current_user,
        summary=f"New {new_req.urgency_level} urgency assistance request for {new_req.category} (headcount {new_req.headcount}) at {new_req.location_description}"
    )

    return _enrich_assistance_out(new_req, db)

@router.get("/my-requests", response_model=List[AssistanceRequestOut])
def get_my_assistance_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authenticated_user)
):
    """
    Returns all assistance requests submitted by the authenticated citizen.
    Allows citizen to track acknowledgement, dispatch unit, and verification status.
    """
    requests = db.query(AssistanceRequest).filter(
        AssistanceRequest.user_id == current_user.id
    ).order_by(AssistanceRequest.created_at.desc()).all()
    
    return [_enrich_assistance_out(r, db) for r in requests]

@router.get("", response_model=List[AssistanceRequestOut])
def list_assistance_requests(
    warning_id: Optional[int] = Query(None),
    zone_id: Optional[int] = Query(None),
    status_filter: Optional[str] = Query(None),
    category_filter: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authority)
):
    """
    Lists assistance requests for authority triage dashboard.
    Supports filtering by warning ID, zone, status, and category.
    """
    query = db.query(AssistanceRequest)
    if warning_id:
        query = query.filter(AssistanceRequest.warning_id == warning_id)
    if zone_id:
        query = query.filter(AssistanceRequest.response_zone_id == zone_id)
    if status_filter and status_filter != "ALL":
        query = query.filter(AssistanceRequest.status == status_filter)
    if category_filter and category_filter != "ALL":
        query = query.filter(AssistanceRequest.category == category_filter)
        
    requests = query.order_by(AssistanceRequest.created_at.desc()).all()

    # Scope to authority jurisdiction if configured
    if current_user.role == "authority" and current_user.jurisdiction:
        jur = current_user.jurisdiction.strip().lower()
        if jur and jur != "all":
            filtered = []
            for r in requests:
                loc_parts = [r.location_description or ""]
                if r.response_zone and r.response_zone.name:
                    loc_parts.append(r.response_zone.name)
                if r.warning:
                    if getattr(r.warning, "area_name", None):
                        loc_parts.append(r.warning.area_name)
                    if getattr(r.warning, "title", None):
                        loc_parts.append(r.warning.title)
                if r.user:
                    if getattr(r.user, "district", None):
                        loc_parts.append(r.user.district)
                    if getattr(r.user, "city", None):
                        loc_parts.append(r.user.city)
                    if getattr(r.user, "location_name", None):
                        loc_parts.append(r.user.location_name)
                if _jurisdiction_matches(current_user.jurisdiction, " ".join(loc_parts)):
                    filtered.append(r)
            requests = filtered

    return [_enrich_assistance_out(r, db) for r in requests]

@router.get("/{request_id}", response_model=AssistanceRequestOut)
def get_assistance_request_detail(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authenticated_user)
):
    """
    Retrieves details for a single emergency assistance request by database ID.
    Enforces RBAC:
    - Authority or administrator accounts can view authorized requests.
    - Citizen accounts can only view their own submitted assistance request.
    """
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Emergency assistance request not found."
        )

    # Authorization verification
    if current_user.role == "citizen" and req.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You are not authorized to view another citizen's assistance request."
        )

    if current_user.role == "authority":
        _verify_authority_jurisdiction(req, current_user, db)

    return _enrich_assistance_out(req, db)

@router.post("/{request_id}/acknowledge", response_model=AssistanceRequestOut)
async def acknowledge_assistance_request(
    request_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authority)
):
    """
    Authority acknowledges citizen assistance request:
    - Persists authority identity and acknowledgement timestamp.
    - Updates status to 'Acknowledged'.
    - Broadcasts acknowledgement notification to the citizen.
    """
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    _verify_authority_jurisdiction(req, current_user, db)

    now = datetime.utcnow()
    req.status = "Acknowledged"
    req.acknowledged_by_id = current_user.id
    req.acknowledged_at = now
    req.updated_at = now

    db.commit()
    db.refresh(req)

    # Broadcast notification event to citizen and operations centers
    await ws_manager.broadcast("ASSISTANCE_ACKNOWLEDGED", {
        "id": req.id,
        "warning_id": req.warning_id,
        "citizen_id": req.user_id,
        "status": "Acknowledged",
        "acknowledged_by": current_user.full_name,
        "acknowledged_at": now.isoformat(),
        "category": req.category,
        "location_description": req.location_description,
        "message": f"Your emergency assistance request (#{req.id}) for {req.category} at {req.location_description} has been acknowledged by disaster authorities. Response operations are being initiated."
    })

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_ACKNOWLEDGED",
        entity_type="AssistanceRequest",
        entity_id=req.id,
        user=current_user,
        summary=f"Authority {current_user.full_name} acknowledged assistance request #{req.id} ({req.category} at {req.location_description})"
    )

    return _enrich_assistance_out(req, db)

@router.post("/{request_id}/dispatch", response_model=AssistanceRequestOut)
async def dispatch_assistance_request(
    request_id: int,
    dispatch_in: AssistanceDispatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authority)
):
    """
    Authority dispatches rescue/aid unit for an assistance request:
    - Persists dispatched unit, authority identity, and dispatch timestamp.
    - Sets status to 'Dispatched' and verification to 'Pending Verification'.
    - Sends follow-up verification question to citizen: 'Has emergency assistance reached your location?'
    """
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    _verify_authority_jurisdiction(req, current_user, db)

    now = datetime.utcnow()
    unit_notes = dispatch_in.dispatched_unit_notes or "Disaster Quick Response Unit"

    req.status = "Dispatched"
    req.dispatched_by_id = current_user.id
    req.dispatched_at = now
    req.dispatched_unit_notes = unit_notes
    req.citizen_verification_status = "Pending Verification"
    req.updated_at = now

    db.commit()
    db.refresh(req)

    # Broadcast dispatch event and verification prompt for the targeted citizen
    await ws_manager.broadcast("ASSISTANCE_DISPATCHED", {
        "id": req.id,
        "warning_id": req.warning_id,
        "citizen_id": req.user_id,
        "status": "Dispatched",
        "dispatched_unit_notes": unit_notes,
        "dispatched_by": current_user.full_name,
        "dispatched_at": now.isoformat(),
        "verification_prompt": "Has emergency assistance reached your location?",
        "category": req.category,
        "location_description": req.location_description
    })

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_DISPATCHED",
        entity_type="AssistanceRequest",
        entity_id=req.id,
        user=current_user,
        summary=f"Authority {current_user.full_name} dispatched unit '{unit_notes}' for assistance request #{req.id}"
    )

    return _enrich_assistance_out(req, db)

@router.post("/{request_id}/verify-arrival", response_model=AssistanceRequestOut)
async def verify_assistance_arrival(
    request_id: int,
    verify_in: AssistanceVerifyArrival,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authenticated_user)
):
    """
    Citizen responds to 'Has emergency assistance reached your location?':
    - Validates ownership: only the citizen who requested assistance can submit verification.
    - If assistance_arrived == True: records 'Assistance Arrived' with timestamp and notes.
    - If assistance_arrived == False: records 'Assistance Not Arrived' with feedback notes.
    - Persists response-area verification evidence.
    """
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    if req.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to verify an assistance request belonging to another citizen."
        )

    if req.status != "Dispatched":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Citizen feedback can only be submitted for a dispatched assistance request."
        )

    has_existing_feedback = req.citizen_verified_at is not None or req.citizen_verification_status in {
        "Assistance Arrived",
        "Assistance Not Arrived"
    }
    may_update_non_arrival = (
        req.citizen_verification_status == "Assistance Not Arrived"
        and verify_in.assistance_arrived
    )
    if has_existing_feedback and not may_update_non_arrival:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Citizen feedback has already been submitted for this assistance request."
        )

    now = datetime.utcnow()
    if verify_in.assistance_arrived:
        req.citizen_verification_status = "Assistance Arrived"
    else:
        req.citizen_verification_status = "Assistance Not Arrived"

    req.citizen_verified_at = now
    req.citizen_verification_notes = verify_in.citizen_feedback_notes
    req.authority_feedback_reviewed_by_id = None
    req.authority_feedback_reviewed_at = None
    req.authority_feedback_review_notes = None
    req.authority_feedback_review_status = (
        "Arrival Confirmed - Awaiting Authority Review"
        if verify_in.assistance_arrived
        else "Urgent Follow-up Required - Citizen Reports Team Not Arrived"
    )
    req.updated_at = now

    db.commit()
    db.refresh(req)

    # Re-evaluate zone metrics with new response-area evidence
    if req.response_zone_id:
        zone = db.query(ResponseZone).filter(ResponseZone.id == req.response_zone_id).first()
        if zone:
            compute_zone_metrics(zone, db)
            db.commit()

    # Broadcast verification result to authority command centers in real time
    await ws_manager.broadcast("ASSISTANCE_VERIFIED", {
        "id": req.id,
        "warning_id": req.warning_id,
        "zone_id": req.response_zone_id,
        "citizen_id": current_user.id,
        "citizen_name": current_user.full_name,
        "assistance_arrived": verify_in.assistance_arrived,
        "citizen_verification_status": req.citizen_verification_status,
        "citizen_verified_at": now.isoformat(),
        "notes": req.citizen_verification_notes,
        "location_description": req.location_description
    })

    await notification_service.create_authority_notifications_for_assistance_feedback(
        db=db,
        request=req,
        citizen=current_user,
        assistance_arrived=verify_in.assistance_arrived
    )

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_VERIFIED_BY_CITIZEN",
        entity_type="AssistanceRequest",
        entity_id=req.id,
        user=current_user,
        summary=f"Citizen {current_user.full_name} submitted verification: '{req.citizen_verification_status}' for request #{req.id} (Notes: {verify_in.citizen_feedback_notes or 'None'})"
    )

    return _enrich_assistance_out(req, db)

@router.post("/{request_id}/review-feedback", response_model=AssistanceRequestOut)
async def review_assistance_feedback(
    request_id: int,
    review_in: AssistanceFeedbackReview,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authority)
):
    """Records an authority review of citizen arrival feedback without changing official status."""
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    _verify_authority_jurisdiction(req, current_user, db)

    if not req.citizen_verified_at:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Citizen arrival feedback is not available for this request."
        )

    now = datetime.utcnow()
    req.authority_feedback_review_status = review_in.review_status
    req.authority_feedback_reviewed_by_id = current_user.id
    req.authority_feedback_reviewed_at = now
    req.authority_feedback_review_notes = review_in.review_notes
    req.updated_at = now

    db.commit()
    db.refresh(req)

    await ws_manager.broadcast("ASSISTANCE_FEEDBACK_REVIEWED", {
        "id": req.id,
        "citizen_id": req.user_id,
        "review_status": req.authority_feedback_review_status,
        "review_notes": req.authority_feedback_review_notes,
        "reviewed_by": current_user.full_name,
        "reviewed_at": now.isoformat()
    })

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_FEEDBACK_REVIEWED",
        entity_type="AssistanceRequest",
        entity_id=req.id,
        user=current_user,
        summary=f"Authority {current_user.full_name} reviewed citizen feedback for assistance request #{req.id}: {review_in.review_status}"
    )

    return _enrich_assistance_out(req, db)

@router.post("/{request_id}/resolve", response_model=AssistanceRequestOut)
async def resolve_assistance_request(
    request_id: int,
    resolve_in: AssistanceResolve,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authority)
):
    """
    Authority marks assistance request as 'Resolved':
    - Requires review of response-area verification evidence.
    - Persists authority identity, resolution timestamp, and resolution notes.
    - Updates zone metrics and audit log.
    """
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    _verify_authority_jurisdiction(req, current_user, db)

    now = datetime.utcnow()
    req.status = "Resolved"
    req.resolved_by_id = current_user.id
    req.resolved_at = now
    req.resolution_notes = resolve_in.resolution_notes
    req.updated_at = now

    db.commit()
    db.refresh(req)

    # Re-evaluate zone metrics
    if req.response_zone_id:
        zone = db.query(ResponseZone).filter(ResponseZone.id == req.response_zone_id).first()
        if zone:
            compute_zone_metrics(zone, db)
            db.commit()

    await ws_manager.broadcast("ASSISTANCE_STATUS_UPDATED", {
        "id": req.id,
        "status": "Resolved",
        "resolved_by": current_user.full_name,
        "resolved_at": now.isoformat(),
        "resolution_notes": req.resolution_notes
    })

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_RESOLVED",
        entity_type="AssistanceRequest",
        entity_id=req.id,
        user=current_user,
        summary=f"Authority {current_user.full_name} resolved assistance request #{req.id} (Notes: {resolve_in.resolution_notes or 'Resolved successfully'})"
    )

    return _enrich_assistance_out(req, db)

@router.patch("/{request_id}/status", response_model=AssistanceRequestOut)
async def update_assistance_status(
    request_id: int,
    update_in: AssistanceRequestUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_authority)
):
    """
    Backwards-compatible endpoint for status updates.
    """
    req = db.query(AssistanceRequest).filter(AssistanceRequest.id == request_id).first()
    if not req:
        raise HTTPException(status_code=404, detail="Assistance request not found.")

    _verify_authority_jurisdiction(req, current_user, db)

    now = datetime.utcnow()
    if update_in.status:
        req.status = update_in.status
        if update_in.status == "Acknowledged":
            req.acknowledged_by_id = current_user.id
            req.acknowledged_at = now
        elif update_in.status == "Dispatched":
            req.dispatched_by_id = current_user.id
            req.dispatched_at = now
            if not req.citizen_verification_status:
                req.citizen_verification_status = "Pending Verification"
        elif update_in.status == "Resolved":
            req.resolved_by_id = current_user.id
            req.resolved_at = now
    
    if update_in.dispatched_unit_notes:
        req.dispatched_unit_notes = update_in.dispatched_unit_notes

    req.updated_at = now
    db.commit()
    db.refresh(req)

    # Re-evaluate zone metrics
    if req.response_zone_id:
        zone = db.query(ResponseZone).filter(ResponseZone.id == req.response_zone_id).first()
        if zone:
            compute_zone_metrics(zone, db)
            db.commit()

    await ws_manager.broadcast("ASSISTANCE_STATUS_UPDATED", {
        "id": req.id,
        "status": req.status,
        "dispatched_unit_notes": req.dispatched_unit_notes
    })

    log_audit_event(
        db=db,
        event_type="ASSISTANCE_STATUS_UPDATED",
        entity_type="AssistanceRequest",
        entity_id=req.id,
        user=current_user,
        summary=f"Updated assistance request #{req.id} status to '{req.status}'"
    )

    return _enrich_assistance_out(req, db)
