import pytest
from datetime import datetime
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database import SessionLocal
from backend.app.models.user import User
from backend.app.models.assistance_request import AssistanceRequest
from backend.app.models.authority_notification import AuthorityNotification
from backend.app.services.auth_service import create_access_token
from backend.app.services.assistance_ai_service import extract_assistance_with_ai

client = TestClient(app)

def test_full_emergency_assistance_scenarios():
    print("\n" + "=" * 70)
    print("EMERGENCY ASSISTANCE FEATURE: FULL VERIFICATION (TESTS A - H)")
    print("=" * 70)

    db = SessionLocal()
    try:
        # Retrieve existing test accounts
        patna_citizen = db.query(User).filter(User.id == 10).first()
        mumbai_citizen = db.query(User).filter(User.id == 8).first()
        patna_authority = db.query(User).filter(User.id == 9).first()
        mumbai_authority = db.query(User).filter(User.id == 19).first()

        assert patna_citizen is not None, "Patna citizen (ID 10) must exist"
        assert mumbai_citizen is not None, "Mumbai citizen (ID 8) must exist"
        assert patna_authority is not None, "Patna authority (ID 9) must exist"
        assert mumbai_authority is not None, "Mumbai authority (ID 19) must exist"

        patna_cit_token = create_access_token({"sub": str(patna_citizen.id), "role": patna_citizen.role})
        mumbai_cit_token = create_access_token({"sub": str(mumbai_citizen.id), "role": mumbai_citizen.role})
        patna_auth_token = create_access_token({"sub": str(patna_authority.id), "role": patna_authority.role})
        mumbai_auth_token = create_access_token({"sub": str(mumbai_authority.id), "role": mumbai_authority.role})

        # Clean any prior assistance requests for test user 10 to ensure fresh state
        db.query(AuthorityNotification).filter(
            AuthorityNotification.recipient_id.in_([patna_authority.id, mumbai_authority.id])
        ).delete(synchronize_session=False)
        db.query(AssistanceRequest).filter(AssistanceRequest.user_id.in_([patna_citizen.id, mumbai_citizen.id])).delete(synchronize_session=False)
        db.commit()

        # -------------------------------------------------------------
        # TEST A: Manual emergency request submission by Citizen
        # -------------------------------------------------------------
        print("\n--- TEST A: Manual Emergency Request Submission ---")
        manual_payload = {
            "category": "evacuation",
            "urgency_level": "Critical",
            "headcount": 3,
            "location_description": "Rajendra Nagar Sector A, Near Market Bridge",
            "contact_phone": "+91 9876543210",
            "special_notes": "Ground floor submerged, elderly person needs stretcher."
        }
        res_a = client.post(
            "/api/v1/assistance",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json=manual_payload
        )
        assert res_a.status_code == 201, f"Expected 201 Created, got {res_a.status_code}: {res_a.text}"
        req_a_data = res_a.json()
        req_a_id = req_a_data["id"]
        assert req_a_data["status"] == "Pending"
        assert req_a_data["category"] == "evacuation"
        assert req_a_data["headcount"] == 3
        assert req_a_data["user_id"] == patna_citizen.id
        assert req_a_data["warning_id"] is not None
        print(f"  [OK] Manual request #{req_a_id} created with status 'Pending' and warning #{req_a_data['warning_id']}")

        # -------------------------------------------------------------
        # TEST B: AI-assisted emergency understanding & request submission
        # -------------------------------------------------------------
        print("\n--- TEST B: AI-Assisted Emergency Understanding ---")
        hindi_text = "हम 4 लोग राजेंद्र नगर में पानी से घिरे हैं। कृपया नाव भेजें।"
        res_b_understand = client.post(
            "/api/v1/assistance/understand",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json={"text": hindi_text, "language_hint": "hi"}
        )
        assert res_b_understand.status_code == 200, f"Expected 200, got {res_b_understand.status_code}: {res_b_understand.text}"
        understand_data = res_b_understand.json()
        assert understand_data["category"] == "evacuation"
        assert understand_data["headcount"] == 4
        print(f"  [OK] AI understood emergency: Category='{understand_data['category']}', Headcount={understand_data['headcount']}, Provider='{understand_data.get('provider')}'")

        # Submit AI-assisted request with distinct location to avoid duplicate trigger
        ai_payload = {
            "category": understand_data["category"],
            "urgency_level": understand_data["urgency_level"],
            "headcount": understand_data["headcount"],
            "location_description": "Rajendra Nagar, House 42, Danapur",
            "contact_phone": "+91 9811223344",
            "special_notes": understand_data.get("situation_summary"),
            "original_description": hindi_text,
            "ai_reviewed": True,
            "ai_processing_status": "reviewed_and_applied"
        }
        res_b_create = client.post(
            "/api/v1/assistance",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json=ai_payload
        )
        assert res_b_create.status_code == 201
        req_b_data = res_b_create.json()
        req_b_id = req_b_data["id"]
        assert req_b_data["ai_reviewed"] is True
        print(f"  [OK] AI-reviewed request #{req_b_id} created successfully")

        # -------------------------------------------------------------
        # TEST C: AI provider fallback / offline notice verification
        # -------------------------------------------------------------
        print("\n--- TEST C: AI Provider Fallback / Controlled Extraction ---")
        res_status = client.get("/api/v1/assistance/ai-status")
        assert res_status.status_code == 200
        status_data = res_status.json()
        assert "configured" in status_data
        assert "provider_label" in status_data
        print(f"  [OK] AI status endpoint returned: Configured={status_data['configured']}, Provider='{status_data['provider_label']}'")

        # -------------------------------------------------------------
        # TEST D: Validation rejection on missing location or invalid headcount
        # -------------------------------------------------------------
        print("\n--- TEST D: Input Validation Rejection ---")
        # Blank location
        res_d1 = client.post(
            "/api/v1/assistance",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json={"category": "evacuation", "headcount": 2, "location_description": "   "}
        )
        assert res_d1.status_code == 422, f"Expected 422 for blank location, got {res_d1.status_code}"
        print("  [OK] Blank location properly rejected with 422 Unprocessable Entity")

        # Zero headcount
        res_d2 = client.post(
            "/api/v1/assistance",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json={"category": "evacuation", "headcount": 0, "location_description": "Valid Location"}
        )
        assert res_d2.status_code == 422, f"Expected 422 for zero headcount, got {res_d2.status_code}"
        print("  [OK] Zero headcount properly rejected with 422 Unprocessable Entity")

        # -------------------------------------------------------------
        # TEST E: Duplicate submission prevention
        # -------------------------------------------------------------
        print("\n--- TEST E: Duplicate Submission Prevention ---")
        res_e = client.post(
            "/api/v1/assistance",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json=manual_payload  # Identical to Request A within 15 seconds
        )
        assert res_e.status_code == 409, f"Expected 409 Conflict for duplicate submission, got {res_e.status_code}"
        print(f"  [OK] Duplicate submission properly blocked with 409 Conflict: {res_e.json()['detail']}")

        # -------------------------------------------------------------
        # TEST F: Citizen request history & persistence
        # -------------------------------------------------------------
        print("\n--- TEST F: Citizen Request History ---")
        res_f = client.get(
            "/api/v1/assistance/my-requests",
            headers={"Authorization": f"Bearer {patna_cit_token}"}
        )
        assert res_f.status_code == 200
        my_reqs = res_f.json()
        assert len(my_reqs) == 2, f"Expected 2 requests for citizen 10, got {len(my_reqs)}"
        req_ids = [r["id"] for r in my_reqs]
        assert req_a_id in req_ids
        assert req_b_id in req_ids
        print(f"  [OK] Citizen 10 retrieved history with {len(my_reqs)} submitted requests (IDs: {req_ids})")

        # -------------------------------------------------------------
        # TEST G: Authority processing workflow (Acknowledge -> Dispatch -> Verify -> Resolve)
        # -------------------------------------------------------------
        print("\n--- TEST G: Authority Processing Lifecycle ---")
        # 1. Authority lists requests
        res_g_list = client.get(
            "/api/v1/assistance",
            headers={"Authorization": f"Bearer {patna_auth_token}"}
        )
        assert res_g_list.status_code == 200
        auth_reqs = res_g_list.json()
        assert any(r["id"] == req_a_id for r in auth_reqs), f"Request #{req_a_id} must appear in authority queue"
        print(f"  [OK] Request #{req_a_id} is visible in Patna Authority queue ({len(auth_reqs)} total requests)")

        # 2. Authority Acknowledges
        res_g_ack = client.post(
            f"/api/v1/assistance/{req_a_id}/acknowledge",
            headers={"Authorization": f"Bearer {patna_auth_token}"}
        )
        assert res_g_ack.status_code == 200
        assert res_g_ack.json()["status"] == "Acknowledged"
        assert res_g_ack.json()["acknowledged_by_id"] == patna_authority.id
        print(f"  [OK] Request #{req_a_id} Acknowledged by {patna_authority.full_name}")

        # 3. Authority Dispatches
        res_g_disp = client.post(
            f"/api/v1/assistance/{req_a_id}/dispatch",
            headers={"Authorization": f"Bearer {patna_auth_token}"},
            json={"dispatched_unit_notes": "NDRF Quick Response Boat Unit 4"}
        )
        assert res_g_disp.status_code == 200
        assert res_g_disp.json()["status"] == "Dispatched"
        assert res_g_disp.json()["dispatched_unit_notes"] == "NDRF Quick Response Boat Unit 4"
        assert res_g_disp.json()["citizen_verification_status"] == "Pending Verification"
        print(f"  [OK] Request #{req_a_id} Dispatched: NDRF Quick Response Boat Unit 4")

        # 4. Citizen Confirms Arrival
        res_g_verif = client.post(
            f"/api/v1/assistance/{req_a_id}/verify-arrival",
            headers={"Authorization": f"Bearer {patna_cit_token}"},
            json={"assistance_arrived": True, "citizen_feedback_notes": "Rescue boat arrived safely at our location."}
        )
        assert res_g_verif.status_code == 200
        assert res_g_verif.json()["citizen_verification_status"] == "Assistance Arrived"
        print(f"  [OK] Citizen verified arrival: 'Assistance Arrived'")

        # 5. Authority Resolves
        res_g_res = client.post(
            f"/api/v1/assistance/{req_a_id}/resolve",
            headers={"Authorization": f"Bearer {patna_auth_token}"},
            json={"resolution_notes": "All 3 family members evacuated safely to Sector B Community Hall."}
        )
        assert res_g_res.status_code == 200
        assert res_g_res.json()["status"] == "Resolved"
        assert res_g_res.json()["resolution_notes"] is not None
        print(f"  [OK] Request #{req_a_id} Resolved by Authority")

        # 6. Verify Citizen Portal reflects updated status
        res_g_cit_check = client.get(
            f"/api/v1/assistance/{req_a_id}",
            headers={"Authorization": f"Bearer {patna_cit_token}"}
        )
        assert res_g_cit_check.status_code == 200
        assert res_g_cit_check.json()["status"] == "Resolved"
        print(f"  [OK] Citizen Portal reflects status='Resolved' and notes")

        # -------------------------------------------------------------
        # TEST H: Privacy and Authority Jurisdiction Authorization
        # -------------------------------------------------------------
        print("\n--- TEST H: Privacy and Jurisdiction Authorization ---")
        # 1. Citizen 8 (Mumbai) cannot see Citizen 10's (Patna) request in history
        res_h_priv = client.get(
            "/api/v1/assistance/my-requests",
            headers={"Authorization": f"Bearer {mumbai_cit_token}"}
        )
        assert res_h_priv.status_code == 200
        mumbai_cit_reqs = res_h_priv.json()
        assert not any(r["id"] == req_a_id for r in mumbai_cit_reqs)
        print("  [OK] Citizen 8 (Mumbai) cannot see Citizen 10's private assistance requests")

        # 2. Citizen 8 cannot view Citizen 10's request detail
        res_h_detail = client.get(
            f"/api/v1/assistance/{req_a_id}",
            headers={"Authorization": f"Bearer {mumbai_cit_token}"}
        )
        assert res_h_detail.status_code == 403, f"Expected 403 Forbidden, got {res_h_detail.status_code}"
        print("  [OK] Citizen 8 denied access to Citizen 10's request with 403 Forbidden")

        # 3. Mumbai Authority cannot modify Patna request outside jurisdiction
        res_h_jurisdiction = client.post(
            f"/api/v1/assistance/{req_b_id}/acknowledge",
            headers={"Authorization": f"Bearer {mumbai_auth_token}"}
        )
        assert res_h_jurisdiction.status_code == 403, f"Expected 403 Forbidden for cross-jurisdiction authority, got {res_h_jurisdiction.status_code}"
        print(f"  [OK] Cross-jurisdiction authority action properly blocked with 403: {res_h_jurisdiction.json()['detail']}")

        print("\n" + "=" * 70)
        print("ALL TESTS (A, B, C, D, E, F, G, H) PASSED PERFECTLY!")
        print("=" * 70)
    finally:
        db.close()
