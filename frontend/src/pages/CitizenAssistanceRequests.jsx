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
  Phone,
  AlertTriangle,
  MessageSquare,
  Plus
} from 'lucide-react';

export function CitizenAssistanceRequests() {
  const { user } = useAuth();
  const { addToast } = useNotification();
  const { subscribe } = useWebSocket();
  const { requests, loading, error, refreshRequests, addRequest } = useAssistanceRequests();
  const [warnings, setWarnings] = useState([]);
  const [warningsLoading, setWarningsLoading] = useState(true);
  const [selectedFilter, setSelectedFilter] = useState('total');
  const [feedbackForms, setFeedbackForms] = useState({});
  const [feedbackSelections, setFeedbackSelections] = useState({});
  const [feedbackSubmitting, setFeedbackSubmitting] = useState({});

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
    if (!dateStr) return '-';
    try {
      const d = new Date(dateStr);
      if (Number.isNaN(d.getTime())) return '-';
      return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });
    } catch {
      return '-';
    }
  };

  const submitCitizenFeedback = async (requestId, selection = feedbackSelections[requestId]) => {
    if (!selection || feedbackSubmitting[requestId]) return;
    setFeedbackSubmitting((current) => ({ ...current, [requestId]: true }));
    try {
      await api.verifyAssistanceArrival(requestId, {
        assistance_arrived: selection === 'yes',
        citizen_feedback_notes: null
      });
      await refreshRequests();
      setFeedbackForms((current) => ({ ...current, [requestId]: false }));
      setFeedbackSelections((current) => ({ ...current, [requestId]: null }));
      addToast(
        'Thank you. Your confirmation has been sent to the disaster management authority.',
        'success',
        9000
      );
    } catch (err) {
      addToast(err.message || 'Could not submit your response.', 'danger');
    } finally {
      setFeedbackSubmitting((current) => ({ ...current, [requestId]: false }));
    }
  };

  if (loading || warningsLoading) {
    return <LoadingSpinner text="Loading your emergency assistance requests..." fullPage />;
  }

  // Dynamic Summary Metrics
  const totalRequests = requests.length;
  const pendingCount = requests.filter((r) => r.status === 'Pending').length;
  const resolvedCount = requests.filter((r) => r.status === 'Resolved').length;
  const sortedRequests = [...requests].sort((a, b) => {
    const aTime = a.created_at ? new Date(a.created_at).getTime() : 0;
    const bTime = b.created_at ? new Date(b.created_at).getTime() : 0;
    if (Number.isFinite(aTime) && Number.isFinite(bTime) && aTime !== bTime) return bTime - aTime;
    return (Number(b.id) || 0) - (Number(a.id) || 0);
  });
  const filteredRequests = selectedFilter === 'pending'
    ? sortedRequests.filter((request) => request.status === 'Pending')
    : selectedFilter === 'resolved'
      ? sortedRequests.filter((request) => request.status === 'Resolved')
      : sortedRequests;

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
        <button
          type="button"
          className={`assistance-summary-card ${selectedFilter === 'total' ? 'is-active' : ''}`}
          onClick={() => setSelectedFilter('total')}
          aria-pressed={selectedFilter === 'total'}
        >
          <div className="summary-icon-box icon-orange" aria-hidden="true">
            <FileText size={28} color="#ea580c" strokeWidth={2.2} />
          </div>
          <div className="summary-details">
            <span className="summary-label">Total Requests</span>
            <strong className="summary-value">{totalRequests}</strong>
          </div>
        </button>

        <button
          type="button"
          className={`assistance-summary-card ${selectedFilter === 'pending' ? 'is-active' : ''}`}
          onClick={() => setSelectedFilter('pending')}
          aria-pressed={selectedFilter === 'pending'}
        >
          <div className="summary-icon-box icon-orange" aria-hidden="true">
            <Clock size={28} color="#ea580c" strokeWidth={2.2} />
          </div>
          <div className="summary-details">
            <span className="summary-label">Pending</span>
            <strong className="summary-value">{pendingCount}</strong>
          </div>
        </button>

        <button
          type="button"
          className={`assistance-summary-card ${selectedFilter === 'resolved' ? 'is-active' : ''}`}
          onClick={() => setSelectedFilter('resolved')}
          aria-pressed={selectedFilter === 'resolved'}
        >
          <div className="summary-icon-box icon-green" aria-hidden="true">
            <CheckCircle2 size={28} color="#16a34a" strokeWidth={2.2} />
          </div>
          <div className="summary-details">
            <span className="summary-label">Resolved</span>
            <strong className="summary-value">{resolvedCount}</strong>
          </div>
        </button>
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
      <div className="assistance-table-shell">
        <div className="assistance-table-scroll" role="region" aria-label="Emergency assistance requests table" tabIndex="0">
          <table className="assistance-requests-table">
            <thead>
              <tr>
                <th scope="col">Request #</th>
                <th scope="col">Type</th>
                <th scope="col">Number of People</th>
                <th scope="col">Location</th>
                <th scope="col">Special Needs</th>
                <th scope="col">Status</th>
                <th scope="col">Submitted At</th>
                <th scope="col">Contact</th>
              </tr>
            </thead>
            <tbody>
              {filteredRequests.length === 0 ? (
                <tr>
                  <td className="assistance-table-empty" colSpan="8">
                    {error
                      ? 'Unable to display requests.'
                      : requests.length === 0
                        ? 'No emergency assistance requests submitted yet.'
                        : selectedFilter === 'pending'
                          ? 'No pending requests found'
                          : selectedFilter === 'resolved'
                            ? 'No resolved requests found'
                            : 'No assistance requests found'}
                  </td>
                </tr>
              ) : filteredRequests.map((req) => {
                const status = req.status || 'Pending';
                const statusClass = status.toLowerCase().replace(/\s+/g, '-');
                const categoryName = (req.category || 'Evacuation')
                  .replace(/_/g, ' ')
                  .replace(/\b\w/g, (letter) => letter.toUpperCase());
                const hasCitizenFeedback = Boolean(req.citizen_verified_at);
                const isDispatched = req.status === 'Dispatched';
                const isFeedbackFormOpen = Boolean(feedbackForms[req.id]);
                const selectedFeedback = feedbackSelections[req.id];

                return (
                  <React.Fragment key={req.id}>
                    <tr>
                      <td className="assistance-request-number">#{req.id ?? '-'}</td>
                      <td className="assistance-type-cell">{categoryName}{categoryName.toLowerCase().endsWith('assistance') ? '' : ' Assistance'}</td>
                      <td className="assistance-people-cell">{req.headcount ?? '-'}</td>
                      <td className="assistance-location-cell">{req.location_description || '-'}</td>
                      <td className="assistance-needs-cell">{req.special_notes || '-'}</td>
                      <td>
                        <span className={`assistance-status-badge status-${statusClass}`}>
                          {status === 'Resolved' ? <CheckCircle2 size={15} aria-hidden="true" /> : <Clock size={15} aria-hidden="true" />}
                          <span>{status}</span>
                        </span>
                        {status === 'Acknowledged' && (
                          <div className="assistance-status-detail">
                            {req.acknowledged_at
                              ? `Acknowledged at ${formatRequestTime(req.acknowledged_at)}`
                              : 'Emergency teams are coordinating a response.'}
                          </div>
                        )}
                        {status === 'Dispatched' && (
                          <div className="assistance-status-detail">
                            {req.dispatched_unit_notes || 'Response team dispatched'}
                            {req.dispatched_at && ` • ${formatRequestTime(req.dispatched_at)}`}
                          </div>
                        )}
                        {status === 'Resolved' && req.resolution_notes && (
                          <div className="assistance-status-detail">{req.resolution_notes}</div>
                        )}
                      </td>
                      <td className="assistance-time-cell">{formatRequestTime(req.created_at)}</td>
                      <td className="assistance-contact-cell">
                        {req.contact_phone ? <span><Phone size={14} aria-hidden="true" />{req.contact_phone}</span> : '-'}
                      </td>
                    </tr>
                    {isDispatched && (
                      <tr className="assistance-feedback-row">
                        <td colSpan="8">
                          {hasCitizenFeedback ? (
                            <div className={`citizen-feedback-submitted ${req.citizen_verification_status === 'Assistance Not Arrived' ? 'is-negative' : 'is-positive'}`}>
                              {req.citizen_verification_status === 'Assistance Arrived'
                                ? <CheckCircle2 size={18} aria-hidden="true" />
                                : <AlertTriangle size={18} aria-hidden="true" />}
                              <div>
                                <strong>{req.citizen_verification_status === 'Assistance Arrived' ? 'You confirmed that the team has arrived.' : 'You reported that the team has not arrived.'}</strong>
                                <span>Submitted {formatRequestTime(req.citizen_verified_at)}{req.authority_feedback_review_status ? ` • ${req.authority_feedback_review_status}` : ''}</span>
                                {req.citizen_verification_status === 'Assistance Not Arrived' && (
                                  <button
                                    type="button"
                                    className="btn btn-outline btn-sm"
                                    disabled={feedbackSubmitting[req.id]}
                                    onClick={() => submitCitizenFeedback(req.id, 'yes')}
                                  >
                                    {feedbackSubmitting[req.id] ? 'Updating...' : 'Update: the team has arrived'}
                                  </button>
                                )}
                              </div>
                            </div>
                          ) : isFeedbackFormOpen ? (
                            <div className="citizen-feedback-form">
                              <div className="citizen-feedback-question">
                                <MessageSquare size={18} aria-hidden="true" />
                                <div>
                                  <h3>Has the emergency response team reached your location?</h3>
                                </div>
                              </div>
                              <div className="citizen-feedback-options" role="radiogroup" aria-label="Response team arrival feedback">
                                <button type="button" role="radio" aria-checked={selectedFeedback === 'yes'} className={`citizen-feedback-option yes ${selectedFeedback === 'yes' ? 'is-selected' : ''}`} onClick={() => setFeedbackSelections((current) => ({ ...current, [req.id]: 'yes' }))}>
                                  <CheckCircle2 size={20} aria-hidden="true" /><span>Yes, the team has arrived.</span>
                                </button>
                                <button type="button" role="radio" aria-checked={selectedFeedback === 'no'} className={`citizen-feedback-option no ${selectedFeedback === 'no' ? 'is-selected' : ''}`} onClick={() => setFeedbackSelections((current) => ({ ...current, [req.id]: 'no' }))}>
                                  <AlertTriangle size={20} aria-hidden="true" /><span>No, the team has not arrived.</span>
                                </button>
                              </div>
                              <div className="citizen-feedback-actions">
                                <button type="button" className="btn btn-outline" onClick={() => { setFeedbackForms((current) => ({ ...current, [req.id]: false })); setFeedbackSelections((current) => ({ ...current, [req.id]: null })); }}>Cancel</button>
                                <button type="button" className="btn btn-primary" disabled={!selectedFeedback || feedbackSubmitting[req.id]} onClick={() => submitCitizenFeedback(req.id)}>
                                  {feedbackSubmitting[req.id] ? 'Submitting...' : 'Submit Feedback'}
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div className="citizen-feedback-prompt">
                              <span>The response team has been dispatched.</span>
                              <button type="button" className="btn btn-primary" onClick={() => setFeedbackForms((current) => ({ ...current, [req.id]: true }))}>
                                <MessageSquare size={15} aria-hidden="true" /><span>Provide Feedback</span>
                              </button>
                            </div>
                          )}
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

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
