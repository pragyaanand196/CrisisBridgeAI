import React, { useState, useRef, useEffect } from 'react';
import { Modal } from '../common/Modal';
import { api } from '../../services/api';
import {
  HelpCircle,
  HeartPulse,
  Home,
  Droplets,
  Users,
  Send,
  AlertTriangle,
  Mic,
  Square,
  RotateCcw,
  Trash2,
  Sparkles,
  CheckCircle2,
  Edit3,
  FileText,
  Volume2,
  RefreshCw,
  Phone,
  MapPin,
  Check
} from 'lucide-react';

export function AssistanceModal({
  isOpen,
  onClose,
  warningId,
  zoneId,
  affectedArea = '',
  warningTitle = '',
  registeredLocation = '',
  contactPhoneDefault = '',
  onSubmitHelp,
  loading = false
}) {
  // Existing Form States (Preserved)
  const [category, setCategory] = useState('evacuation');
  const [urgencyLevel, setUrgencyLevel] = useState('High');
  const [headcount, setHeadcount] = useState(1);
  const [locationDesc, setLocationDesc] = useState('');
  const [contactPhone, setContactPhone] = useState(contactPhoneDefault || '');
  const [specialNotes, setSpecialNotes] = useState('');
  const [errorMessage, setErrorMessage] = useState(null);

  // Sync contact phone default when modal opens if empty
  useEffect(() => {
    if (isOpen && contactPhoneDefault && !contactPhone) {
      setContactPhone(contactPhoneDefault);
    }
  }, [isOpen, contactPhoneDefault]);

  // New Generative AI Emergency Understanding States
  const [inputTab, setInputTab] = useState('type'); // 'type' | 'voice'
  const [typedSituation, setTypedSituation] = useState('');
  const [voiceTranscript, setVoiceTranscript] = useState('');

  // Audio Recording States
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [audioBlob, setAudioBlob] = useState(null);
  const [audioUrl, setAudioUrl] = useState(null);
  const [transcribing, setTranscribing] = useState(false);
  const [micError, setMicError] = useState(null);

  // MediaRecorder & speech recognition refs
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);
  const timerIntervalRef = useRef(null);
  const speechRecognitionRef = useRef(null);
  const finalTranscriptRef = useRef('');
  const serverTranscribedRef = useRef(false);
  const [transcriptionProvider, setTranscriptionProvider] = useState(null);

  // AI Extraction & Review Panel States
  const [extracting, setExtracting] = useState(false);
  const [aiError, setAiError] = useState(null);
  const [aiExtractedData, setAiExtractedData] = useState(null);
  const [hasAppliedAi, setHasAppliedAi] = useState(false);
  const [appliedNotice, setAppliedNotice] = useState(null);

  // Active Citizen Confirmation State
  const [citizenConfirmed, setCitizenConfirmed] = useState(true);

  const assistanceCategories = [
    { id: 'evacuation', label: 'Evacuation & Rescue', icon: <Users size={18} />, desc: 'Trapped or need safe extraction to elevated shelter' },
    { id: 'medical', label: 'Medical Emergency', icon: <HeartPulse size={18} />, desc: 'Urgent injury, illness, prescription or ambulance needed' },
    { id: 'shelter', label: 'Shelter Placement', icon: <Home size={18} />, desc: 'Need temporary accommodation or relief camp space' },
    { id: 'food_water', label: 'Food & Clean Water', icon: <Droplets size={18} />, desc: 'Critical shortage of safe drinking water or ration' },
    { id: 'special_needs', label: 'Elderly / Special Needs', icon: <HelpCircle size={18} />, desc: 'Mobility support, infant care, or specialized equipment' },
  ];

  // Cleanup media recording when component unmounts or closes
  useEffect(() => {
    return () => {
      if (timerIntervalRef.current) clearInterval(timerIntervalRef.current);
      if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
        mediaRecorderRef.current.stop();
      }
      if (audioUrl) {
        URL.revokeObjectURL(audioUrl);
      }
    };
  }, [audioUrl]);

  // Handle Recording Timer
  useEffect(() => {
    if (isRecording) {
      setRecordingSeconds(0);
      timerIntervalRef.current = setInterval(() => {
        setRecordingSeconds((prev) => prev + 1);
      }, 1000);
    } else {
      if (timerIntervalRef.current) clearInterval(timerIntervalRef.current);
    }
  }, [isRecording]);

  // Start Voice Recording
  const startRecording = async () => {
    setMicError(null);
    setTranscriptionProvider(null);
    audioChunksRef.current = [];
    finalTranscriptRef.current = '';
    serverTranscribedRef.current = false;

    // Optional client-side browser speech recognition for real-time multilingual preview/backup
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition) {
      try {
        const recognizer = new SpeechRecognition();
        recognizer.continuous = true;
        recognizer.interimResults = true;
        recognizer.lang = 'hi-IN'; // Supports Hindi Devanagari, Hinglish & English
        recognizer.onresult = (event) => {
          if (serverTranscribedRef.current) return;
          let interim = '';
          let finalized = finalTranscriptRef.current;
          for (let i = event.resultIndex; i < event.results.length; ++i) {
            const seg = event.results[i][0]?.transcript || '';
            if (event.results[i].isFinal) {
              finalized = finalized ? `${finalized.trim()} ${seg.trim()}` : seg.trim();
            } else {
              interim += seg;
            }
          }
          finalTranscriptRef.current = finalized;
          const combined = [finalized, interim.trim()].filter(Boolean).join(' ').trim();
          if (combined) {
            setVoiceTranscript(combined);
          }
        };
        recognizer.onerror = () => { };
        speechRecognitionRef.current = recognizer;
        recognizer.start();
      } catch (e) {
        console.warn('Browser SpeechRecognition not active:', e);
      }
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      let mimeType = 'audio/webm';
      if (!MediaRecorder.isTypeSupported('audio/webm')) {
        if (MediaRecorder.isTypeSupported('audio/mp4')) mimeType = 'audio/mp4';
        else if (MediaRecorder.isTypeSupported('audio/ogg')) mimeType = 'audio/ogg';
        else mimeType = '';
      }

      const mediaRecorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      mediaRecorderRef.current = mediaRecorder;

      mediaRecorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          audioChunksRef.current.push(event.data);
        }
      };

      mediaRecorder.onstop = async () => {
        const blob = new Blob(audioChunksRef.current, { type: mimeType || 'audio/webm' });
        setAudioBlob(blob);
        const url = URL.createObjectURL(blob);
        setAudioUrl(url);

        // Stop all audio stream tracks
        stream.getTracks().forEach((track) => track.stop());

        // Stop browser speech recognizer if running
        if (speechRecognitionRef.current) {
          try {
            speechRecognitionRef.current.stop();
          } catch (e) { }
        }

        // Send recorded audio to backend for authenticated server-side Gemini transcription
        await processAudioTranscription(blob, mimeType || 'audio/webm', finalTranscriptRef.current);
      };

      mediaRecorder.start(250);
      setIsRecording(true);
    } catch (err) {
      console.error('Microphone access failed:', err);
      let msg = 'Could not access microphone.';
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        msg = 'Microphone permission was denied. Please allow microphone access in your browser address bar, or type your emergency situation directly.';
      } else if (err.name === 'NotFoundError' || err.name === 'DevicesNotFoundError') {
        msg = 'No microphone device was detected on your system. Please use the text input or Voice Transcript box below.';
      }
      setMicError(msg);
      setIsRecording(false);
    }
  };

  // Stop Recording
  const stopRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state === 'recording') {
      mediaRecorderRef.current.stop();
      setIsRecording(false);
    }
  };

  // Discard Recording
  const discardRecording = () => {
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    setAudioBlob(null);
    setAudioUrl(null);
    setVoiceTranscript('');
    finalTranscriptRef.current = '';
    serverTranscribedRef.current = false;
    setTranscriptionProvider(null);
    setIsRecording(false);
    setRecordingSeconds(0);
    setMicError(null);
  };

  // Transcribe Audio via Authenticated Backend API
  const processAudioTranscription = async (blob, mimeType, fallbackBuffer = '') => {
    setTranscribing(true);
    setMicError(null);
    try {
      const formData = new FormData();
      const ext = mimeType.includes('mp4') ? 'mp4' : mimeType.includes('wav') ? 'wav' : 'webm';
      formData.append('file', blob, `emergency_recording.${ext}`);

      const result = await api.transcribeEmergencyAudio(formData);
      if (result && result.success && result.transcript) {
        serverTranscribedRef.current = true;
        setVoiceTranscript(result.transcript);
        setTranscriptionProvider(result.provider || 'Google Gemini');
      } else {
        // Preserve any browser speech backup without discarding transcript, and always surface error
        if (fallbackBuffer && fallbackBuffer.trim()) {
          setVoiceTranscript((prev) => prev.trim() || fallbackBuffer.trim());
        }
        setMicError(result?.error || 'Voice transcription did not return text. You can edit the transcript below or type your emergency situation.');
      }
    } catch (err) {
      console.warn('Server transcription error:', err);
      if (fallbackBuffer && fallbackBuffer.trim()) {
        setVoiceTranscript((prev) => prev.trim() || fallbackBuffer.trim());
      }
      setMicError(err?.message || 'Server transcription service is unavailable. Your transcript is preserved — you can edit it below or type directly.');
    } finally {
      setTranscribing(false);
    }
  };

  // Trigger Generative AI Extraction
  const handleReviewExtractedInfo = async () => {
    const textToAnalyze = [typedSituation.trim(), voiceTranscript.trim()].filter(Boolean).join('\n\n');
    if (!textToAnalyze) {
      setAiError('Please enter an emergency description or record your voice before reviewing.');
      return;
    }

    setExtracting(true);
    setAiError(null);
    setAppliedNotice(null);

    try {
      const result = await api.understandEmergencySituation({
        text: textToAnalyze,
        language_hint: 'auto'
      });
      if (!result || !result.is_generative_ai || result.extractionStatus !== 'success') {
        setAiExtractedData(null);
        setAiError(result?.error || 'Google Gemini could not extract your emergency details right now. Your description is preserved — please retry or complete the form manually below.');
        return;
      }
      setAiExtractedData(result);
    } catch (err) {
      console.error('Gemini emergency extraction error:', err);
      setAiExtractedData(null);
      setAiError(err.message || 'Unable to process emergency description via Google Gemini right now. Your description is preserved — please complete and submit the form manually below.');
    } finally {
      setExtracting(false);
    }
  };

  // Apply Extracted Values into Existing Form Fields
  const handleApplyToForm = () => {
    if (!aiExtractedData) return;

    if (aiExtractedData.category && assistanceCategories.some((c) => c.id === aiExtractedData.category)) {
      setCategory(aiExtractedData.category);
    }
    if (aiExtractedData.headcount && Number.isInteger(aiExtractedData.headcount) && aiExtractedData.headcount > 0) {
      setHeadcount(aiExtractedData.headcount);
    }
    if (aiExtractedData.urgency_level && ['Critical', 'High', 'Medium'].includes(aiExtractedData.urgency_level)) {
      setUrgencyLevel(aiExtractedData.urgency_level);
    }
    const locVal = aiExtractedData.location_description || aiExtractedData.current_location_or_landmark;
    if (locVal && locVal.trim()) {
      setLocationDesc(locVal.trim());
    }
    const phoneVal = aiExtractedData.contact_phone || aiExtractedData.contact_phone_number;
    if (phoneVal && phoneVal.trim()) {
      setContactPhone(phoneVal.trim());
    }
    const notesVal = aiExtractedData.special_notes || (aiExtractedData.additional_needs && aiExtractedData.additional_needs.length > 0 ? aiExtractedData.additional_needs.join('; ') : '');
    if (notesVal && notesVal.trim()) {
      setSpecialNotes(notesVal.trim());
    }

    setHasAppliedAi(true);
    if (aiExtractedData.location_needs_confirmation) {
      setAppliedNotice('AI-extracted details applied to fields below. ⚠️ Please verify your current rescue location before submitting.');
    } else {
      setAppliedNotice('AI-extracted information applied to the fields below. Please review and verify before submitting.');
    }
  };

  // Format Elapsed Time (MM:SS)
  const formatTime = (secs) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  };

  // Form Submit Handler
  const handleSubmit = (e) => {
    if (e && e.preventDefault) e.preventDefault();

    const parsedHeadcount = parseInt(headcount, 10);
    if (!headcount || isNaN(parsedHeadcount) || parsedHeadcount < 1) {
      setErrorMessage('Please enter a valid number of people (at least 1).');
      return;
    }

    if (!locationDesc.trim()) {
      setErrorMessage('Please provide your approximate location or landmark so rescue teams can reach you.');
      return;
    }

    setCitizenConfirmed(true);
    setErrorMessage(null);

    const submissionPayload = {
      warning_id: warningId,
      response_zone_id: zoneId || null,
      category,
      urgency_level: urgencyLevel,
      headcount: parsedHeadcount,
      location_description: locationDesc.trim(),
      contact_phone: contactPhone.trim() || null,
      special_notes: specialNotes.trim() || null,
      // Metadata for Generative AI Understanding
      original_description: typedSituation.trim() || null,
      voice_transcript: voiceTranscript.trim() || null,
      detected_language: aiExtractedData?.detected_language || null,
      ai_summary: aiExtractedData?.situation_summary || null,
      ai_extracted_data: aiExtractedData ? JSON.stringify(aiExtractedData) : null,
      ai_reviewed: hasAppliedAi,
      ai_processing_status: hasAppliedAi
        ? (aiExtractedData?.is_generative_ai ? 'reviewed_and_applied' : 'fallback_used')
        : (typedSituation || voiceTranscript ? 'manual_override' : 'manual_only')
    };

    onSubmitHelp(submissionPayload);
  };

  const handleClose = () => {
    if (isRecording) stopRecording();
    discardRecording();
    setErrorMessage(null);
    setAiError(null);
    setMicError(null);
    setAiExtractedData(null);
    setHasAppliedAi(false);
    setCitizenConfirmed(true);
    setLocationDesc('');
    setContactPhone('');
    setSpecialNotes('');
    setHeadcount(1);
    setUrgencyLevel('High');
    setCategory('evacuation');
    setTypedSituation('');
    setVoiceTranscript('');
    onClose();
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={handleClose}
      title="Request Emergency Assistance"
      overlayClassName="citizen-assistance-modal-overlay"
      contentClassName="citizen-assistance-modal-dialog"
      headerClassName="citizen-assistance-modal-header"
      bodyClassName="citizen-assistance-modal-body"
      actionsClassName="citizen-assistance-modal-actions"
      actions={
        <>
          <button
            type="button"
            className="btn btn-outline"
            onClick={handleClose}
            disabled={loading || extracting || isRecording}
            id="btn-cancel-assistance"
          >
            Cancel
          </button>
          <button
            type="submit"
            form="emergency-assistance-form"
            className="btn btn-primary"
            disabled={loading || extracting || isRecording}
            onClick={handleSubmit}
            id="btn-submit-assistance"
            style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}
          >
            <Send size={15} />
            <span>{loading ? 'Submitting...' : 'Send Help Request'}</span>
          </button>
        </>
      }
    >
      <form
        id="emergency-assistance-form"
        className="citizen-assistance-form-shell"
        onSubmit={handleSubmit}
      >
        {errorMessage && (
          <div className="citizen-assistance-error-banner" role="alert">
            <AlertTriangle size={16} style={{ flexShrink: 0 }} />
            <span>{errorMessage}</span>
          </div>
        )}

        {/* ── NEW SECTION: Describe Your Emergency Situation (Generative AI) ── */}
        <div className="citizen-assistance-ai-container">
          <div className="citizen-assistance-section-title" style={{ marginBottom: '0.45rem' }}>
            <Sparkles size={14} color="#8b3a2b" />
            <span>Describe Your Emergency Situation</span>
          </div>
          <p className="citizen-assistance-ai-desc">
            Describe what is happening and what help you need. You can type your message or explain it using your voice in English, Hindi, or a mixture of both. Our AI assistant will organize the information to help authorities understand your situation.
          </p>

          {/* Mode Tabs: Type vs Voice */}
          <div className="citizen-assistance-input-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={inputTab === 'type'}
              className={`citizen-assistance-tab-btn${inputTab === 'type' ? ' is-active' : ''}`}
              onClick={() => setInputTab('type')}
            >
              <FileText size={15} />
              <span>Option 1 – Type Your Situation</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={inputTab === 'voice'}
              className={`citizen-assistance-tab-btn${inputTab === 'voice' ? ' is-active' : ''}`}
              onClick={() => setInputTab('voice')}
            >
              <Mic size={15} />
              <span>Option 2 – Describe Using Voice</span>
            </button>
          </div>

          {/* Option 1: Type Your Situation */}
          {inputTab === 'type' && (
            <div className="citizen-assistance-group no-mb">
              <label className="citizen-assistance-label" htmlFor="assistance-typed-situation">
                Type Your Emergency Description <span className="hint">(English, हिन्दी, or Hinglish)</span>
              </label>
              <textarea
                id="assistance-typed-situation"
                className="form-textarea citizen-assistance-main-textarea"
                rows={5}
                placeholder="Example: पानी मेरे घर में घुस रहा है। मेरे परिवार में चार लोग हैं और हमें सुरक्षित स्थान पर जाने के लिए मदद चाहिए।"
                value={typedSituation}
                onChange={(e) => {
                  setTypedSituation(e.target.value);
                  if (aiError) setAiError(null);
                }}
                style={{ fontSize: '0.90rem', lineHeight: 1.5 }}
              />
            </div>
          )}

          {/* Option 2: Describe Using Voice */}
          {inputTab === 'voice' && (
            <div className="citizen-assistance-group no-mb">
              <div className="citizen-assistance-voice-box">
                {micError && (
                  <div className="citizen-assistance-error-banner" style={{ marginBottom: '0.75rem', textAlign: 'left' }}>
                    <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                    <span>{micError}</span>
                  </div>
                )}

                {/* Idle State: Start Recording */}
                {!isRecording && !audioBlob && (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.5rem' }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={startRecording}
                      disabled={transcribing}
                      style={{
                        padding: '0.65rem 1.4rem',
                        fontSize: '0.92rem',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '8px'
                      }}
                    >
                      <Mic size={18} />
                      <span>Describe Using Voice</span>
                    </button>
                    <small style={{ color: 'var(--text-muted)', fontSize: '0.78rem' }}>
                      Click to speak in English, Hindi, or mixed Hindi-English
                    </small>
                  </div>
                )}

                {/* Active Recording State */}
                {isRecording && (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.65rem' }}>
                    <div className="citizen-assistance-recording-status">
                      <div className="recording-dot" />
                      <span>Recording Voice ({formatTime(recordingSeconds)})</span>
                    </div>
                    <p style={{ margin: '0 0 0.5rem 0', fontSize: '0.82rem', color: '#6e5c53' }}>
                      Speak clearly describing your situation, location, and people needing help...
                    </p>
                    <button
                      type="button"
                      className="btn"
                      onClick={stopRecording}
                      style={{
                        background: '#dc2626',
                        color: '#ffffff',
                        border: 'none',
                        padding: '0.55rem 1.25rem',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        fontWeight: 600
                      }}
                    >
                      <Square size={14} />
                      <span>Stop Recording</span>
                    </button>
                  </div>
                )}

                {/* Recorded Audio Playback & Re-record */}
                {!isRecording && audioBlob && (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.75rem' }}>
                    {transcribing && (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: 'var(--color-terracotta)', fontSize: '0.84rem', fontWeight: 600 }}>
                        <RefreshCw size={14} className="spin" />
                        <span>Converting voice to text...</span>
                      </div>
                    )}
                    {audioUrl && (
                      <audio controls src={audioUrl} style={{ width: '100%', maxWidth: '380px', height: '40px' }} />
                    )}
                    <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                      <button
                        type="button"
                        className="btn btn-outline btn-sm"
                        onClick={startRecording}
                        disabled={transcribing}
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}
                      >
                        <RotateCcw size={13} />
                        <span>Record Again</span>
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline btn-sm"
                        onClick={discardRecording}
                        disabled={transcribing}
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', color: '#dc2626', borderColor: '#fca5a5' }}
                      >
                        <Trash2 size={13} />
                        <span>Discard Audio</span>
                      </button>
                    </div>
                  </div>
                )}
              </div>

              {/* Editable Voice Transcript (always accessible in Voice mode so user can review, edit, or paste) */}
              <div style={{ marginTop: '0.75rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.25rem' }}>
                  <label className="citizen-assistance-label" htmlFor="assistance-voice-transcript" style={{ marginBottom: 0 }}>
                    Voice Transcript <span className="hint">(review and edit before AI extraction)</span>
                  </label>
                  {transcriptionProvider && (
                    <span style={{ fontSize: '0.72rem', fontWeight: 600, color: '#065f46', background: '#ecfdf5', border: '1px solid #a7f3d0', padding: '2px 8px', borderRadius: '999px' }}>
                      Transcribed via {transcriptionProvider}
                    </span>
                  )}
                </div>
                <textarea
                  id="assistance-voice-transcript"
                  className="form-textarea citizen-assistance-main-textarea"
                  rows={4}
                  placeholder="Your spoken words will appear here after recording (or you may type/paste a voice transcript directly to test). You can edit corrections before clicking Review Extracted Information."
                  value={voiceTranscript}
                  onChange={(e) => {
                    setVoiceTranscript(e.target.value);
                    if (aiError) setAiError(null);
                  }}
                  style={{ fontSize: '0.88rem' }}
                />
              </div>
            </div>
          )}

          {/* Action to Trigger AI Extraction */}
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '1rem', flexWrap: 'wrap', gap: '0.5rem' }}>
            <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
              {typedSituation || voiceTranscript ? 'Ready to analyze emergency details' : 'Enter text or record voice above'}
            </span>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleReviewExtractedInfo}
              disabled={extracting || (!typedSituation.trim() && !voiceTranscript.trim())}
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: '7px',
                padding: '0.55rem 1.15rem'
              }}
            >
              <Sparkles size={16} />
              <span>{extracting ? 'Understanding your emergency...' : 'Review Extracted Information'}</span>
            </button>
          </div>

          {aiError && (
            <div className="citizen-assistance-error-banner" style={{ marginTop: '0.85rem' }}>
              <AlertTriangle size={15} style={{ flexShrink: 0 }} />
              <span>{aiError}</span>
            </div>
          )}

          {appliedNotice && (
            <div
              style={{
                marginTop: '0.85rem',
                padding: '0.65rem 0.95rem',
                background: '#f0fdf4',
                border: '1px solid #bbf7d0',
                borderRadius: '8px',
                color: '#15803d',
                fontSize: '0.84rem',
                fontWeight: 600,
                display: 'flex',
                alignItems: 'center',
                gap: '6px'
              }}
            >
              <CheckCircle2 size={16} />
              <span>{appliedNotice}</span>
            </div>
          )}

          {/* ── Extracted Information Review Panel ── */}
          {aiExtractedData && (
            <div className="citizen-assistance-ai-review-card" aria-label="Review Extracted Information">
              <div className="citizen-assistance-review-header">
                <h4 className="citizen-assistance-review-title">
                  <Sparkles size={16} color="#d97706" />
                  <span>Review Extracted Information</span>
                </h4>
                <span
                  style={{
                    fontSize: '0.72rem',
                    background: '#ecfdf5',
                    color: '#065f46',
                    border: '1px solid #a7f3d0',
                    padding: '3px 9px',
                    borderRadius: '999px',
                    fontWeight: 700,
                    letterSpacing: '0.02em'
                  }}
                >
                  Gemini AI extraction completed • {aiExtractedData.provider || 'Google Gemini'}
                </span>
              </div>

              {aiExtractedData.error && (
                <div className="citizen-assistance-error-banner" style={{ marginBottom: '0.75rem', background: '#fffbeb', borderColor: '#fde68a', color: '#92400e' }}>
                  <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                  <span>{aiExtractedData.error}</span>
                </div>
              )}

              {/* 1. Situation Summary */}
              <div className="citizen-assistance-review-full" style={{ marginBottom: '0.75rem' }}>
                <span className="citizen-assistance-review-item-label">1. Your Situation Summary</span>
                <p style={{ margin: 0, fontSize: '0.88rem', color: '#451a03', lineHeight: 1.5 }}>
                  {aiExtractedData.situation_summary}
                </p>
              </div>

              {/* Grid of Extracted Fields */}
              <div className="citizen-assistance-review-grid">
                {/* 2. Assistance Category */}
                <div className="citizen-assistance-review-item">
                  <span className="citizen-assistance-review-item-label">2. Type of Assistance Needed</span>
                  <p className="citizen-assistance-review-item-val" style={{ color: '#8b3a2b' }}>
                    {aiExtractedData.category_label || aiExtractedData.assistance_type || aiExtractedData.category}
                  </p>
                </div>

                {/* 3. Headcount */}
                <div className="citizen-assistance-review-item">
                  <span className="citizen-assistance-review-item-label">3. Number of People</span>
                  <p className="citizen-assistance-review-item-val">
                    {aiExtractedData.headcount ? `${aiExtractedData.headcount} ${aiExtractedData.headcount === 1 ? 'person' : 'people'}` : 'Not specified (defaulting to 1)'}
                  </p>
                </div>

                {/* 4. Urgency Level */}
                <div className="citizen-assistance-review-item">
                  <span className="citizen-assistance-review-item-label">4. Urgency Level</span>
                  <p className="citizen-assistance-review-item-val" style={{ color: aiExtractedData.urgency_level === 'Critical' ? '#dc2626' : '#c2410c' }}>
                    {aiExtractedData.urgency_level}
                  </p>
                  {aiExtractedData.urgency_reason && (
                    <small style={{ display: 'block', fontSize: '0.74rem', color: '#78350f', marginTop: 2 }}>
                      {aiExtractedData.urgency_reason}
                    </small>
                  )}
                </div>

                {/* 5. Location */}
                <div className="citizen-assistance-review-item">
                  <span className="citizen-assistance-review-item-label">5. Current Location or Landmark</span>
                  <p className="citizen-assistance-review-item-val">
                    {aiExtractedData.location_description || aiExtractedData.current_location_or_landmark || <span style={{ color: '#b45309', fontStyle: 'italic' }}>Not provided in description</span>}
                  </p>
                  {aiExtractedData.current_location && aiExtractedData.landmark && (
                    <small style={{ display: 'block', fontSize: '0.74rem', color: '#6e5c53', marginTop: 2 }}>
                      Area: {aiExtractedData.current_location} • Landmark: {aiExtractedData.landmark}
                    </small>
                  )}
                  {aiExtractedData.location_needs_confirmation && (aiExtractedData.location_description || aiExtractedData.current_location_or_landmark) && (
                    <small style={{ display: 'block', fontSize: '0.74rem', color: '#b45309', marginTop: 2, fontWeight: 600 }}>
                      ⚠️ Residential location identified. Please confirm this is where rescue is needed.
                    </small>
                  )}
                </div>

                {/* 6. Contact Phone */}
                <div className="citizen-assistance-review-item">
                  <span className="citizen-assistance-review-item-label">6. Contact Phone Number</span>
                  <p className="citizen-assistance-review-item-val">
                    {aiExtractedData.contact_phone || aiExtractedData.contact_phone_number || <span style={{ color: '#92400e', fontStyle: 'italic' }}>Not provided</span>}
                  </p>
                </div>

                {/* 7. Additional Needs */}
                <div className="citizen-assistance-review-item">
                  <span className="citizen-assistance-review-item-label">7. Additional Needs</span>
                  <p className="citizen-assistance-review-item-val" style={{ fontSize: '0.82rem' }}>
                    {aiExtractedData.special_notes || (aiExtractedData.additional_needs && aiExtractedData.additional_needs.length > 0 ? aiExtractedData.additional_needs.join(', ') : <span style={{ color: '#92400e', fontStyle: 'italic' }}>None specified</span>)}
                  </p>
                </div>

                {/* Emergency Conditions */}
                {aiExtractedData.emergency_conditions && aiExtractedData.emergency_conditions.length > 0 && (
                  <div className="citizen-assistance-review-item" style={{ gridColumn: '1 / -1' }}>
                    <span className="citizen-assistance-review-item-label">Emergency Conditions Reported</span>
                    <p className="citizen-assistance-review-item-val" style={{ fontSize: '0.82rem' }}>
                      {aiExtractedData.emergency_conditions.join(' • ')}
                    </p>
                  </div>
                )}
              </div>

              {/* Clarification Questions */}
              {aiExtractedData.clarification_questions && aiExtractedData.clarification_questions.length > 0 && (
                <div className="citizen-assistance-review-full" style={{ marginBottom: '0.85rem', borderColor: '#bfdbfe', background: '#eff6ff' }}>
                  <span className="citizen-assistance-review-item-label" style={{ color: '#1e40af' }}>
                    Questions for You to Verify
                  </span>
                  <ul className="citizen-assistance-missing-list">
                    {aiExtractedData.clarification_questions.map((q, idx) => (
                      <li key={idx} className="citizen-assistance-missing-item" style={{ color: '#1e3a8a' }}>
                        <HelpCircle size={13} color="#2563eb" style={{ flexShrink: 0 }} />
                        <span>{q}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* 8. Information Still Needed */}
              {aiExtractedData.missing_information && aiExtractedData.missing_information.length > 0 && (
                <div className="citizen-assistance-review-full" style={{ marginBottom: '0.85rem', borderColor: '#fcd34d' }}>
                  <span className="citizen-assistance-review-item-label" style={{ color: '#b45309' }}>
                    8. Information Still Needed
                  </span>
                  <ul className="citizen-assistance-missing-list">
                    {aiExtractedData.missing_information.map((item, idx) => (
                      <li key={idx} className="citizen-assistance-missing-item">
                        <AlertTriangle size={13} color="#d97706" style={{ flexShrink: 0 }} />
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Original citizen statement / voice transcript shown separately for side-by-side comparison */}
              <div style={{ fontSize: '0.78rem', color: '#78350f', borderTop: '1px dashed #fde68a', paddingTop: '0.5rem', marginBottom: '0.5rem', whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>
                <strong>Original Transcript / Statement:</strong> "{[typedSituation.trim(), voiceTranscript.trim()].filter(Boolean).join('\n')}"
              </div>

              {/* Review Actions */}
              <div className="citizen-assistance-review-actions">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => setAiExtractedData(null)}
                >
                  <Edit3 size={13} />
                  <span>Edit Information</span>
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={handleReviewExtractedInfo}
                  disabled={extracting}
                >
                  <RefreshCw size={13} className={extracting ? 'spin' : ''} />
                  <span>Review Again</span>
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  onClick={handleApplyToForm}
                  style={{
                    background: '#8b3a2b',
                    borderColor: '#8b3a2b',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '5px'
                  }}
                >
                  <Check size={14} />
                  <span>Apply to Emergency Form</span>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* ── Section A — Category Selector (Preserved) ── */}
        <div className="citizen-assistance-section citizen-assistance-section-card">
          <div className="citizen-assistance-section-title">
            A. Type of Assistance Needed <span className="req">*</span>
          </div>
          <div className="citizen-assistance-cat-list" role="radiogroup" aria-label="Type of Assistance Needed">
            {assistanceCategories.map((cat) => {
              const isSelected = category === cat.id;
              return (
                <label
                  key={cat.id}
                  className={`citizen-assistance-cat-card${isSelected ? ' is-selected' : ''}`}
                  htmlFor={`assistance-cat-${cat.id}`}
                >
                  <input
                    type="radio"
                    id={`assistance-cat-${cat.id}`}
                    name="assistance_category"
                    value={cat.id}
                    checked={isSelected}
                    onChange={() => setCategory(cat.id)}
                  />
                  <div className="citizen-assistance-cat-content">
                    <span className="citizen-assistance-cat-title">
                      <span className="citizen-assistance-cat-icon">{cat.icon}</span>
                      <span>{cat.label}</span>
                    </span>
                    <span className="citizen-assistance-cat-desc">{cat.desc}</span>
                  </div>
                </label>
              );
            })}
          </div>
        </div>

        {/* ── Sections B & C — Responsive Two-Column Row on Desktop ── */}
        <div className="citizen-assistance-sections-row">
          {/* ── Section B — Headcount & Urgency Level (Preserved) ── */}
          <div className="citizen-assistance-section citizen-assistance-section-card">
            <div className="citizen-assistance-section-title">B. Urgency &amp; Group Size</div>
            <div className="citizen-assistance-grid-2">
              <div className="citizen-assistance-group no-mb">
                <label className="citizen-assistance-label" htmlFor="assistance-headcount-input">
                  Number of People <span className="hint">(headcount)</span>
                </label>
                <input
                  type="number"
                  min="1"
                  max="100"
                  id="assistance-headcount-input"
                  className="form-input"
                  value={headcount}
                  onChange={(e) => setHeadcount(e.target.value)}
                  required
                />
              </div>

              <div className="citizen-assistance-group no-mb">
                <label className="citizen-assistance-label" htmlFor="assistance-urgency-select">
                  Urgency Level
                </label>
                <select
                  id="assistance-urgency-select"
                  className="form-select"
                  value={urgencyLevel}
                  onChange={(e) => setUrgencyLevel(e.target.value)}
                >
                  <option value="Critical">Critical (Immediate Danger)</option>
                  <option value="High">High (Urgent Response)</option>
                  <option value="Medium">Medium (Non-life-threatening)</option>
                </select>
              </div>
            </div>
          </div>

          {/* ── Section C — Location & Contact Details (Preserved) ── */}
          <div className="citizen-assistance-section citizen-assistance-section-card">
            <div className="citizen-assistance-section-title">C. Location &amp; Contact Details</div>

            <div className="citizen-assistance-grid-2">
              {/* Location Landmark */}
              <div className="citizen-assistance-group no-mb">
                <label className="citizen-assistance-label" htmlFor="assistance-location-input">
                  Your Current Location or Landmark <span className="req">*</span>
                </label>
                <input
                  type="text"
                  id="assistance-location-input"
                  className={`form-input${errorMessage && !locationDesc.trim() ? ' input-error' : ''}`}
                  placeholder="e.g. 2nd Floor, Apt 4B, Near Market Bridge"
                  value={locationDesc}
                  onChange={(e) => {
                    setLocationDesc(e.target.value);
                    if (errorMessage) setErrorMessage(null);
                  }}
                  required
                />
                {errorMessage && !locationDesc.trim() && (
                  <span id="assistance-location-error" style={{ color: '#dc2626', fontSize: '0.80rem', fontWeight: 600, display: 'block', marginTop: '4px' }}>
                    {errorMessage}
                  </span>
                )}
                <small className="citizen-assistance-field-helper">
                  Provide cross streets, building names, or visible landmarks to help responders reach you.
                </small>
                {registeredLocation && (
                  <div style={{ marginTop: '0.45rem' }}>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() => {
                        if (!locationDesc.trim()) {
                          setLocationDesc(registeredLocation);
                        } else if (!locationDesc.includes(registeredLocation)) {
                          setLocationDesc(`${locationDesc}, ${registeredLocation}`);
                        }
                        if (errorMessage) setErrorMessage(null);
                      }}
                      style={{ fontSize: '0.78rem', padding: '3px 9px', display: 'inline-flex', alignItems: 'center', gap: '5px', maxWidth: '100%', flexWrap: 'wrap' }}
                    >
                      <MapPin size={12} style={{ flexShrink: 0 }} />
                      <span>Insert registered location: {registeredLocation}</span>
                    </button>
                  </div>
                )}
              </div>

              {/* Phone Number */}
              <div className="citizen-assistance-group no-mb">
                <label className="citizen-assistance-label" htmlFor="assistance-phone-input">
                  Contact Phone Number <span className="hint">(optional)</span>
                </label>
                <input
                  type="tel"
                  id="assistance-phone-input"
                  className="form-input"
                  placeholder="e.g. +91 98765 43210"
                  value={contactPhone}
                  onChange={(e) => setContactPhone(e.target.value)}
                />
              </div>
            </div>
          </div>
        </div>

        {/* ── Section D — Additional Specifics (Preserved) ── */}
        <div className="citizen-assistance-section citizen-assistance-section-card" style={{ marginBottom: '0.5rem' }}>
          <div className="citizen-assistance-section-title">
            D. Additional Specifics <span className="hint">(optional)</span>
          </div>
          <div className="citizen-assistance-group no-mb">
            <label className="citizen-assistance-label" htmlFor="assistance-notes-input">
              Special Medical, Mobility, or Child Needs
            </label>
            <textarea
              id="assistance-notes-input"
              className="form-textarea"
              rows={3}
              placeholder="Any specific medical condition, required prescriptions, mobility limits, infants, elderly, or pregnant individuals..."
              value={specialNotes}
              onChange={(e) => setSpecialNotes(e.target.value)}
            />
          </div>
        </div>

        {/* ── Active Confirmation Checkbox ── */}
        {errorMessage && (
          <div className="citizen-assistance-error-banner" role="alert" style={{ margin: '0.75rem 0' }}>
            <AlertTriangle size={16} style={{ flexShrink: 0 }} />
            <span>{errorMessage}</span>
          </div>
        )}
        <div className="citizen-assistance-confirm-box">
          <input
            type="checkbox"
            id="assistance-citizen-confirm-checkbox"
            checked={citizenConfirmed}
            onChange={(e) => {
              setCitizenConfirmed(e.target.checked);
              if (errorMessage) setErrorMessage(null);
            }}
          />
          <label htmlFor="assistance-citizen-confirm-checkbox" className="citizen-assistance-confirm-label">
            I have reviewed the information above and confirm that it correctly describes the emergency and the help I need.
          </label>
        </div>
      </form>
    </Modal>
  );
}
