import React, { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useNotification } from '../context/NotificationContext';
import { useWebSocket } from '../context/WebSocketContext';
import { useAssistanceRequests } from '../context/AssistanceRequestsContext';
import { AssistanceModal } from '../components/citizen/AssistanceModal';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import {
  FileText,
  Clock,
  CheckCircle2,
  MapPin,
  Phone,
  Truck,
  AlertTriangle,
  Radio,
  LifeBuoy,
  Plus
} from 'lucide-react';

export function CitizenAssistanceRequests() {
  const { user } = useAuth();
  const { addToast } = useNotification();
  const { subscribe } = useWebSocket();
  const { requests, loading, error, refreshRequests, addRequest } = useAssistanceRequests();
  const [warnings, setWarnings] = useState([]);
  const [warningsLoading, setWarningsLoading] = useState(true);

  // Assistance verification feedback inputs per request
  const [verificationNotes, setVerificationNotes] = useState({});
  const [verifyingState, setVerifyingState] = useState({});

  // Assistance modal state
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalLoading, setModalLoading] = useState(false);

  useEffect(() => {
    document.title = 'Emergency Assistance Requests | CrisisBridge AI';
    return () => { document.title = 'CrisisBridge AI'; };
  }, []);

  useEffect(() => {
    let active = true;
    api.getCitizenActiveWarnings()
      .then((activeWarnings) => {
        if (active) setWarnings(Array.isArray(activeWarnings) ? activeWarnings : []);
      })
      .catch((err) => {
        console.error('Failed to load active warnings:', err);
        if (active) addToast('Could not load active warnings.', 'warning');
      })
      .finally(() => {
        if (active) setWarningsLoading(false);
      });

    const unsubAck = subscribe('ASSISTANCE_ACKNOWLEDGED', (data) => {
      if (data && (!data.citizen_id || (user && data.citizen_id === user.id))) {
        addToast(data.message || 'Your emergency assistance request has been acknowledged by disaster authorities.', 'info', 8000);
      }
    });
    const unsubDisp = subscribe('ASSISTANCE_DISPATCHED', (data) => {
      if (data && (!data.citizen_id || (user && data.citizen_id === user.id))) {
        addToast(`Rescue Unit Dispatched: ${data.dispatched_unit_notes || 'Response Team'}. Please confirm when assistance arrives.`, 'warning', 10000);
      }
    });

    return () => {
      active = false;
      unsubAck();
      unsubDisp();
    };
  }, [subscribe, addToast, user]);

  // Handle citizen arrival verification
  const handleVerifyAssistanceArrival = async (requestId, arrived) => {
    const notes = verificationNotes[requestId] || '';
    setVerifyingState((prev) => ({ ...prev, [requestId]: true }));
    try {
      await api.verifyAssistanceArrival(requestId, {
        assistance_arrived: arrived,
        citizen_feedback_notes: notes
      });

      if (arrived) {
        addToast('Arrival verified: You confirmed emergency assistance has reached your location.', 'success', 8000);
      } else {
        addToast('Feedback logged: Disaster command center notified that assistance has not reached you yet.', 'warning', 8000);
      }
      await refreshRequests();
    } catch (err) {
      addToast(err.message || 'Failed to submit verification.', 'danger');
    } finally {
      setVerifyingState((prev) => ({ ...prev, [requestId]: false }));
    }
  };

  // Submit new emergency assistance request
  const handleSubmitNewAssistance = async (payload) => {
    setModalLoading(true);
    try {
      const createdRequest = await api.requestAssistance(payload);
      addRequest(createdRequest);
      // Secondary warning response logger
      if (payload.warning_id) {
        api.submitCitizenResponse({
          warning_id: payload.warning_id,
          response_zone_id: payload.response_zone_id,
          response_type: 'need_help',
          feedback_notes: `Need ${payload.category} assistance for ${payload.headcount} people at ${payload.location_description}`
        }).catch(() => {});
      }
      addToast('Emergency assistance request submitted to disaster command center!', 'success', 9000);
      setIsModalOpen(false);
      if (!(await refreshRequests())) {
        addToast('Your request was submitted, but the latest request list could not be refreshed.', 'warning');
      }
    } catch (err) {
      addToast(err.message || 'Failed to dispatch assistance request.', 'danger');
    } finally {
      setModalLoading(false);
    }
  };

  const formatRequestTime = (dateStr) => {
    if (!dateStr) return '';
    try {
      const d = new Date(dateStr);
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });
    } catch {
      return '';
    }
  };

  if (loading || warningsLoading) {
    return <LoadingSpinner text="Loading your emergency assistance requests..." fullPage />;
  }

  // Dynamic Summary Metrics
  const totalRequests = requests.length;
  const pendingCount = requests.filter((r) => r.status === 'Pending').length;
  const resolvedCount = requests.filter((r) => r.status === 'Resolved').length;

  // Active warning for default modal association
  const defaultWarning = warnings[0] || null;

  return (
    <div className="citizen-assistance-page" role="main" aria-label="Emergency Assistance Requests Page">
      {/* ── Page Header ── */}
      <div className="citizen-assistance-header">
        <div className="citizen-header-text-block">
          <div className="citizen-title-row" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%', flexWrap: 'wrap', gap: '0.75rem' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
              <span className="citizen-title-accent-bar" aria-hidden="true" />
              <h1 className="citizen-assistance-title">Emergency Assistance Requests</h1>
            </div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setIsModalOpen(true)}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '6px',
                padding: '0.45rem 1rem',
                fontSize: '0.85rem'
              }}
              id="btn-request-assistance-header"
            >
              <Plus size={16} />
              <span>Request Assistance</span>
            </button>
          </div>
          <p className="citizen-assistance-subtitle">
            View and track the emergency assistance requests you have submitted.
          </p>
        </div>
      </div>

      {/* ── 3 Horizontally Aligned Summary Cards ── */}
      <div className="assistance-summary-cards" aria-label="Assistance Summary Statistics">
        {/* Card 1: Total Requests */}
        <div className="assistance-summary-card">
          <div className="summary-icon-box icon-orange" aria-hidden="true">
            <FileText size={28} color="#ea580c" strokeWidth={2.2} />
          </div>
          <div className="summary-details">
            <span className="summary-label">Total Requests</span>
            <strong className="summary-value">{totalRequests}</strong>
          </div>
        </div>

        {/* Card 2: Pending */}
        <div className="assistance-summary-card">
          <div className="summary-icon-box icon-orange" aria-hidden="true">
            <Clock size={28} color="#ea580c" strokeWidth={2.2} />
          </div>
          <div className="summary-details">
            <span className="summary-label">Pending</span>
            <strong className="summary-value">{pendingCount}</strong>
          </div>
        </div>

        {/* Card 3: Resolved */}
        <div className="assistance-summary-card">
          <div className="summary-icon-box icon-green" aria-hidden="true">
            <CheckCircle2 size={28} color="#16a34a" strokeWidth={2.2} />
          </div>
          <div className="summary-details">
            <span className="summary-label">Resolved</span>
            <strong className="summary-value">{resolvedCount}</strong>
          </div>
        </div>
      </div>

      {/* ── Requests List or Clean Empty State ── */}
      {error && (
        <div className="citizen-assistance-error-banner" role="alert">
          <span>
            Unable to load your emergency assistance requests. {error.message || 'Please try again.'}
          </span>
          <button type="button" className="btn btn-outline" onClick={refreshRequests}>
            Retry
          </button>
        </div>
      )}
      {requests.length === 0 && !error ? (
        <div className="assistance-empty-card" role="region" aria-label="No Requests Found">
          <div className="assistance-empty-icon-box" aria-hidden="true">
            <LifeBuoy size={44} color="#8b3a2b" />
          </div>
          <h2 className="assistance-empty-heading">No emergency assistance requests submitted yet.</h2>
          <p className="assistance-empty-desc">
            You have not submitted any emergency assistance requests. If you or your family require urgent evacuation, medical aid, or emergency shelter during an active disaster, submit a request below.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setIsModalOpen(true)}
            style={{ marginTop: '0.75rem' }}
          >
            <span>Request Emergency Assistance</span>
          </button>
        </div>
      ) : requests.length > 0 ? (
        <div className="assistance-requests-stack" role="feed" aria-label="Submitted Emergency Requests List">
          {requests.map((req) => {
            const isPending = req.status === 'Pending';
            const isAcknowledged = req.status === 'Acknowledged';
            const isDispatched = req.status === 'Dispatched';
            const isResolved = req.status === 'Resolved';
            const hasVerifiedArrived = req.citizen_verification_status === 'Assistance Arrived';
            const hasVerifiedNotArrived = req.citizen_verification_status === 'Assistance Not Arrived';

            // Left accent color matches status
            const leftBorderColor = isResolved
              ? 'var(--status-stable, #10b981)'
              : isDispatched
                ? 'var(--color-terracotta, #8b3a2b)'
                : '#ea580c';

            const categoryName = (req.category || 'evacuation').replace('_', ' ');

            return (
              <article
                key={req.id}
                className="assistance-request-card"
                style={{ borderLeftColor: leftBorderColor }}
                aria-label={`Assistance Request #${req.id} - ${categoryName}`}
              >
                {/* ── Top Header Row ── */}
                <div className="assistance-card-header">
                  <div className="assistance-card-badges-row">
                    {/* Status Pill Badge */}
                    <span className={`request-pill-badge status-${(req.status || 'pending').toLowerCase()}`}>
                      <span className="badge-bullet" aria-hidden="true" />
                      <span>{req.status?.toUpperCase() || 'PENDING'}</span>
                    </span>

                    {/* Urgency Pill Badge */}
                    <span className={`request-pill-badge urgency-${(req.urgency_level || 'high').toLowerCase()}`}>
                      <span className="badge-bullet" aria-hidden="true" />
                      <span>{req.urgency_level?.toUpperCase() || 'HIGH'}</span>
                    </span>

                    {/* Identifier and Time */}
                    <span className="request-identifier-meta">
                      Request #{req.id} • {formatRequestTime(req.created_at)}
                    </span>
                  </div>

                  {/* Contact Phone (if provided) */}
                  {req.contact_phone && (
                    <div className="assistance-contact-phone" title="Contact Phone Number">
                      <Phone size={14} color="#8b3a2b" aria-hidden="true" />
                      <span>{req.contact_phone}</span>
                    </div>
                  )}
                </div>

                {/* ── Assistance Title ── */}
                <h3 className="assistance-category-title">
                  {categoryName.charAt(0).toUpperCase() + categoryName.slice(1)} Assistance ({req.headcount} {req.headcount === 1 ? 'Person' : 'People'})
                </h3>

                {/* ── Location Row ── */}
                <p className="assistance-location-row">
                  <MapPin size={14} color="#8b3a2b" style={{ display: 'inline', marginRight: 4, verticalAlign: '-1px' }} aria-hidden="true" />
                  <span>{req.location_description}</span>
                </p>

                {/* ── Special Notes / Needs Row (if provided) ── */}
                {req.special_notes && (
                  <p className="assistance-special-notes">
                    <strong>Special Needs:</strong> {req.special_notes}
                  </p>
                )}

                {/* ── Status Information Panel ── */}
                {isPending && (
                  <div className="assistance-status-banner status-banner-pending">
                    <Clock size={20} color="#d97706" style={{ flexShrink: 0 }} aria-hidden="true" />
                    <div className="status-banner-content">
                      <strong className="status-banner-title">
                        Request Submitted — Awaiting Review
                      </strong>
                      <span className="status-banner-desc">
                        Your request has been sent to emergency teams in your zone.
                      </span>
                    </div>
                  </div>
                )}

                {isAcknowledged && (
                  <div className="assistance-status-banner status-banner-acknowledged">
                    <CheckCircle2 size={20} color="#16a34a" style={{ flexShrink: 0 }} aria-hidden="true" />
                    <div className="status-banner-content">
                      <strong className="status-banner-title" style={{ color: '#166534' }}>
                        Request Acknowledged
                      </strong>
                      <span className="status-banner-desc" style={{ color: '#15803d' }}>
                        Emergency teams have reviewed your request and are coordinating help.
                        {req.acknowledged_at ? ` (Acknowledged at ${formatRequestTime(req.acknowledged_at)})` : ''}
                      </span>
                    </div>
                  </div>
                )}

                {isResolved && (
                  <div className="assistance-status-banner status-banner-resolved">
                    <CheckCircle2 size={20} color="#16a34a" style={{ flexShrink: 0 }} aria-hidden="true" />
                    <div className="status-banner-content">
                      <strong className="status-banner-title" style={{ color: '#15803d' }}>
                        Assistance Resolved
                      </strong>
                      <span className="status-banner-desc" style={{ color: '#166534' }}>
                        {req.resolution_notes || 'Emergency response completed.'}
                      </span>
                    </div>
                  </div>
                )}

                {/* ── Actionable Dispatched Status Panel ── */}
                {isDispatched && (
                  <div className="assistance-dispatched-box">
                    <div className="dispatched-header-row">
                      <Truck size={20} color="#8b3a2b" style={{ flexShrink: 0 }} aria-hidden="true" />
                      <div>
                        <strong className="dispatched-title">
                          Rescue Unit Dispatched: {req.dispatched_unit_notes || 'Response Team'}
                        </strong>
                        <span className="dispatched-meta">
                          Dispatched at {formatRequestTime(req.dispatched_at || req.updated_at)}
                        </span>
                      </div>
                    </div>

                    {hasVerifiedArrived ? (
                      <div className="verification-success-alert">
                        <CheckCircle2 size={18} color="#16a34a" style={{ flexShrink: 0 }} aria-hidden="true" />
                        <div>
                          <strong className="verification-success-title">
                            You confirmed help has arrived.
                          </strong>
                          <span className="verification-success-time">
                            Verified at {formatRequestTime(req.citizen_verified_at)}
                            {req.citizen_verification_notes ? ` • "${req.citizen_verification_notes}"` : ''}
                          </span>
                        </div>
                      </div>
                    ) : hasVerifiedNotArrived ? (
                      <div className="verification-pending-action">
                        <div className="verification-not-arrived-alert">
                          <AlertTriangle size={18} color="#dc2626" style={{ flexShrink: 0 }} aria-hidden="true" />
                          <div>
                            <strong className="not-arrived-title">
                              You reported help has not arrived yet.
                            </strong>
                            <span className="not-arrived-desc">
                              Emergency teams have been notified. If help arrives, update your confirmation below:
                            </span>
                          </div>
                        </div>

                        <button
                          type="button"
                          className="btn btn-success btn-sm"
                          onClick={() => handleVerifyAssistanceArrival(req.id, true)}
                          disabled={verifyingState[req.id]}
                        >
                          <CheckCircle2 size={14} />
                          <span>Help Has Now Arrived</span>
                        </button>
                      </div>
                    ) : (
                      <div className="verification-prompt-section">
                        <h4 className="verification-prompt-heading">
                          <Radio size={16} color="#8b3a2b" aria-hidden="true" />
                          <span>Has assistance reached your location?</span>
                        </h4>
                        <p className="verification-prompt-subtitle">
                          Please confirm if emergency teams or supplies have arrived so responders can coordinate.
                        </p>

                        <div className="form-group" style={{ marginBottom: '0.75rem' }}>
                          <input
                            type="text"
                            className="form-input"
                            placeholder="Optional notes for responders..."
                            style={{ fontSize: '0.85rem', padding: '7px 12px' }}
                            value={verificationNotes[req.id] || ''}
                            onChange={(e) => setVerificationNotes({ ...verificationNotes, [req.id]: e.target.value })}
                          />
                        </div>

                        <div className="verification-action-buttons">
                          <button
                            type="button"
                            className="btn btn-success"
                            onClick={() => handleVerifyAssistanceArrival(req.id, true)}
                            disabled={verifyingState[req.id]}
                          >
                            <CheckCircle2 size={16} />
                            <span>Yes, Help Has Arrived</span>
                          </button>

                          <button
                            type="button"
                            className="btn btn-outline"
                            style={{ borderColor: 'rgba(220, 38, 38, 0.4)', color: '#dc2626' }}
                            onClick={() => handleVerifyAssistanceArrival(req.id, false)}
                            disabled={verifyingState[req.id]}
                          >
                            <AlertTriangle size={16} />
                            <span>No, Help Has Not Arrived</span>
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      ) : null}

      {/* ── Request Emergency Assistance Modal (Reusable Component) ── */}
      <AssistanceModal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        warningId={defaultWarning?.id ?? null}
        zoneId={defaultWarning?.response_zone_id || defaultWarning?.zone_id || null}
        affectedArea={defaultWarning?.area_name || defaultWarning?.target_area || ''}
        warningTitle={defaultWarning?.title || ''}
        registeredLocation={user?.location_name || [user?.district, user?.city, user?.state].filter(Boolean).join(', ') || ''}
        contactPhoneDefault={user?.phone_number || ''}
        onSubmitHelp={handleSubmitNewAssistance}
        loading={modalLoading}
      />
    </div>
  );
}
export default CitizenAssistanceRequests;
