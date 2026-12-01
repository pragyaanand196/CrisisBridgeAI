import React, { useEffect, useState, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useNotification } from '../context/NotificationContext';
import { useWebSocket } from '../context/WebSocketContext';
import { ActiveWarningCard } from '../components/citizen/ActiveWarningCard';
import { CitizenFAQSection } from '../components/citizen/CitizenFAQSection';
import { LocationPicker } from '../components/common/LocationPicker';
import { Modal } from '../components/common/Modal';
import { BackButton } from '../components/common/BackButton';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import {
  ShieldCheck,
  MapPin,
  Edit3,
  AlertTriangle,
  CheckCircle2
} from 'lucide-react';

export function CitizenDashboard() {
  const { user, refreshUser } = useAuth();
  const { addToast } = useNotification();
  const { subscribe } = useWebSocket();
  const location = useLocation();

  const [warnings, setWarnings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [respondingState, setRespondingState] = useState({});

  useEffect(() => {
    if (location.state?.roleNotice) {
      addToast(location.state.roleNotice, 'warning', 6000);
      window.history.replaceState({}, document.title);
    }
  }, [location.state, addToast]);

  // Location update modal state
  const [isLocationModalOpen, setIsLocationModalOpen] = useState(false);
  const [pendingLocation, setPendingLocation] = useState(null);
  const [updatingLocation, setUpdatingLocation] = useState(false);

  const loadCitizenData = useCallback(async () => {
    try {
      const warns = await api.getCitizenActiveWarnings().catch(() => []);
      setWarnings(warns || []);
    } catch (err) {
      console.error('Failed to load citizen alerts:', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadCitizenData();

    // Subscribe to live events
    const unsubWarn = subscribe('WARNING_DISTRIBUTED', () => loadCitizenData());
    const unsubCancel = subscribe('WARNING_CANCELLED', () => loadCitizenData());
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
      unsubWarn();
      unsubCancel();
      unsubAck();
      unsubDisp();
    };
  }, [loadCitizenData, subscribe, addToast, user]);

  const handleCitizenResponse = async (payload) => {
    try {
      await api.submitCitizenResponse(payload);
      setRespondingState((prev) => ({
        ...prev,
        [payload.warning_id]: payload.response_type.replace('_', ' ').toUpperCase()
      }));

      if (payload.response_type === 'understand') {
        addToast('Acknowledgement logged: You confirmed you understand safety instructions.', 'success');
      } else if (payload.response_type === 'dont_understand') {
        addToast('Comprehension feedback received. Review simplified guidance below.', 'warning');
      } else if (payload.response_type === 'not_in_area') {
        addToast('Status recorded: Location Mismatch signal logged with disaster command center.', 'info');
      }
    } catch (err) {
      addToast(err.message || 'Failed to submit response.', 'danger');
    }
  };

  const handleCitizenAssistance = async (payload) => {
    try {
      await api.requestAssistance(payload);
      await api.submitCitizenResponse({
        warning_id: payload.warning_id,
        response_zone_id: payload.response_zone_id,
        response_type: 'need_help',
        feedback_notes: `Need ${payload.category} assistance for ${payload.headcount} people at ${payload.location_description}`
      }).catch(() => { });

      addToast('Emergency assistance request dispatched to rescue teams!', 'danger', 10000);
    } catch (err) {
      addToast(err.message || 'Failed to dispatch assistance request.', 'danger');
    }
  };

  const handleSaveLocation = async () => {
    if (!pendingLocation || !pendingLocation.location_name || pendingLocation.latitude == null || pendingLocation.longitude == null) {
      addToast('Please select a location on the map first.', 'warning');
      return;
    }
    if (!pendingLocation.is_confirmed) {
      addToast('Please click "Confirm Location" inside the map before saving.', 'warning');
      return;
    }

    setUpdatingLocation(true);
    try {
      await api.updateCitizenLocation({
        location_name: pendingLocation.location_name,
        latitude: pendingLocation.latitude,
        longitude: pendingLocation.longitude,
        district: pendingLocation.district || '',
        city: pendingLocation.city || '',
        state: pendingLocation.state || '',
        postal_code: pendingLocation.postal_code || '',
        location_accuracy_radius_m: pendingLocation.location_accuracy_radius_m || 500.0
      });
      await refreshUser();
      await loadCitizenData();
      addToast(`Location updated to '${pendingLocation.location_name}'.`, 'success');
      setIsLocationModalOpen(false);
      setPendingLocation(null);
    } catch (err) {
      addToast(err.message || 'Failed to update location. Please try again.', 'danger');
    } finally {
      setUpdatingLocation(false);
    }
  };

  const handleLanguageChange = async (newLang) => {
    if (user) {
      try {
        await api.updateCitizenLanguage({ preferred_language: newLang });
      } catch (err) {
        console.warn('Could not persist language preference:', err);
      }
    }
  };

  if (loading) {
    return <LoadingSpinner text="Checking for active emergency warnings in your area..." fullPage />;
  }

  const hasLocation = user?.latitude !== null && user?.longitude !== null && user?.location_name;

  return (
    <div className="citizen-dashboard">
      {/* ── Upper Disaster Photography Hero Section (Inset Container matching Authority Portal) ── */}
      <section className="citizen-hero-section" aria-label="Citizen Portal Hero">
        <div className="citizen-hero-bg-layer" />
        <div className="citizen-hero-overlay" />

        <div className="citizen-hero-content">
          {/* Top actions bar: Back button left */}
          <div className="citizen-top-actions-bar">
            <BackButton fallbackPath="/" label="Back to Home" />
          </div>

          {/* Heading and subtitle */}
          <div className="citizen-header-main">
            <h1 className="citizen-portal-heading">Citizen Portal</h1>
            <p className="citizen-portal-subtitle">
              Emergency warnings and response updates for your area
            </p>
          </div>

          {/* Registered Location Card inside lower portion of hero container */}
          <div className="citizen-location-card">
            <div className="citizen-location-left">
              <div
                className={`citizen-location-icon-wrapper ${hasLocation ? 'is-active' : 'is-unconfigured'}`}
                aria-hidden="true"
              >
                <MapPin size={22} />
              </div>
              <div className="citizen-location-info">
                <div className="citizen-location-header-row">
                  <span className="citizen-location-tag">
                    YOUR REGISTERED LOCATION
                  </span>
                  {hasLocation && (
                    <span className="citizen-active-status-badge">
                      ACTIVE
                    </span>
                  )}
                </div>
                <strong className="citizen-location-name">
                  {user?.location_name || 'No location configured'}
                </strong>
                <span className="citizen-location-subtext">
                  {hasLocation
                    ? `${[user?.district, user?.city, user?.state].filter(Boolean).join(', ') || 'Registered Location'} • You will receive warnings active for this location`
                    : 'Please set your location to receive warnings for your area'}
                </span>
              </div>
            </div>

            <button
              type="button"
              className="btn-citizen-change-location"
              onClick={() => {
                setPendingLocation({
                  location_name: user?.location_name || '',
                  latitude: user?.latitude || null,
                  longitude: user?.longitude || null,
                  district: user?.district || '',
                  city: user?.city || '',
                  state: user?.state || '',
                  postal_code: user?.postal_code || '',
                  is_confirmed: Boolean(user?.latitude && user?.longitude && user?.location_name)
                });
                setIsLocationModalOpen(true);
              }}
            >
              <Edit3 size={15} />
              <span>{hasLocation ? 'Change Location' : 'Set Location'}</span>
            </button>
          </div>
        </div>
      </section>

      {/* ── Main Body Content: warning section begins directly below hero container ── */}
      <div className="citizen-portal-body">

        {/* Location Not Configured Notice */}
        {!hasLocation && (
          <div className="citizen-unconfigured-notice">
            <AlertTriangle size={24} color="#d97706" style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong style={{ fontSize: '0.98rem', color: '#92400e', display: 'block', marginBottom: 4 }}>
                Location Required for Warnings
              </strong>
              <p style={{ fontSize: '0.86rem', color: '#78350f', margin: 0 }}>
                You have not set your location yet. Please click "Set Location" above so we can show warnings for your area.
              </p>
            </div>
          </div>
        )}

        {/* ── Active Warnings Panel (Empty or Populated Cards) ── */}
        <section className="citizen-warning-panel" aria-label="Disaster Warnings for your area">
          {warnings.length === 0 ? (
            <div className="citizen-warning-empty-state">
              <div className="citizen-empty-shield-icon" aria-hidden="true">
                <ShieldCheck size={38} />
              </div>
              <h2 className="citizen-empty-heading">No active warnings for your area.</h2>
              <p className="citizen-empty-desc">
                There are currently no active emergency warnings for {user?.location_name || 'your area'}.
              </p>

              {/* Decorative Peach & Cream Curved Wave Illustration at Card Bottom */}
              <div className="citizen-empty-wave-decoration" aria-hidden="true">
                <svg viewBox="0 0 1200 120" preserveAspectRatio="none" className="citizen-wave-svg">
                  <path
                    d="M0,45 C180,85 360,25 540,55 C720,85 900,30 1080,50 C1140,56 1175,68 1200,72 L1200,120 L0,120 Z"
                    fill="rgba(251, 234, 222, 0.45)"
                  />
                  <path
                    d="M0,65 C160,35 340,80 520,60 C700,40 880,80 1040,65 C1120,58 1165,72 1200,78 L1200,120 L0,120 Z"
                    fill="rgba(247, 220, 206, 0.65)"
                  />
                </svg>
              </div>
            </div>
          ) : (
            <div className="citizen-active-warnings-stack">
              {warnings.map((warn) => (
                <ActiveWarningCard
                  key={warn.id}
                  warning={warn}
                  onRespond={handleCitizenResponse}
                  onSubmitAssistance={handleCitizenAssistance}
                  onLanguageChange={handleLanguageChange}
                  defaultLanguage={user?.preferred_language || 'en'}
                  registeredLocation={user?.location_name || [user?.district, user?.city, user?.state].filter(Boolean).join(', ') || ''}
                  contactPhoneDefault={user?.phone_number || ''}
                  userResponseState={respondingState[warn.id]}
                />
              ))}
            </div>
          )}
        </section>

        {/* ── Frequently Asked Questions ── */}
        <CitizenFAQSection />
      </div>

      {/* ── Location Update Modal ── */}
      <Modal
        isOpen={isLocationModalOpen}
        onClose={() => {
          if (!updatingLocation) {
            setIsLocationModalOpen(false);
            setPendingLocation(null);
          }
        }}
        title={hasLocation ? 'Change Registered Location' : 'Set Your Location'}
        size="lg"
      >
        <p style={{ fontSize: '0.86rem', color: 'var(--text-muted, #6e5c53)', marginBottom: '1rem' }}>
          Search for your city, town, or village — or click directly on the map.
          Once you see the green <strong>"Location Confirmed"</strong> badge, click{' '}
          <strong>Save Location</strong> to apply the change.
        </p>

        <LocationPicker
          value={pendingLocation || {}}
          onChange={(loc) => setPendingLocation(loc)}
          required={true}
          title="Select New Location"
        />

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.75rem', marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid rgba(255,255,255,0.1)' }}>
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => {
              setIsLocationModalOpen(false);
              setPendingLocation(null);
            }}
            disabled={updatingLocation}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleSaveLocation}
            disabled={updatingLocation || !pendingLocation?.is_confirmed || !pendingLocation?.location_name}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
          >
            <CheckCircle2 size={16} />
            <span>{updatingLocation ? 'Saving...' : 'Save Location'}</span>
          </button>
        </div>
      </Modal>
    </div>
  );
}
