import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from './AuthContext';
import { useWebSocket } from './WebSocketContext';

const AssistanceRequestsContext = createContext(null);
const EMPTY_REQUESTS = [];

async function fetchCitizenRequests(userId) {
  const response = await api.getMyAssistanceRequests();
  if (!Array.isArray(response)) {
    throw new Error('The assistance requests API returned an invalid response.');
  }
  return response.filter((request) => request.user_id === userId);
}

export function AssistanceRequestsProvider({ children }) {
  const { user, loading: authLoading, isCitizen } = useAuth();
  const userId = user?.id;
  const { pathname } = useLocation();
  const { subscribe } = useWebSocket();
  const [requestData, setRequestData] = useState({ userId: null, requests: [] });
  const [loadedUserId, setLoadedUserId] = useState(null);
  const [error, setError] = useState(null);
  const requestVersion = useRef(0);

  const refreshRequests = useCallback(async () => {
    if (!userId || !isCitizen) {
      return true;
    }

    const version = ++requestVersion.current;
    try {
      const requests = await fetchCitizenRequests(userId);
      if (version !== requestVersion.current) return false;

      setRequestData({
        userId,
        requests
      });
      setError(null);
      return true;
    } catch (requestError) {
      if (version !== requestVersion.current) return false;
      setError(requestError);
      return false;
    } finally {
      if (version === requestVersion.current) {
        setLoadedUserId(userId);
      }
    }
  }, [isCitizen, userId]);

  const addRequest = useCallback((request) => {
    if (!userId || !isCitizen || request?.user_id !== userId) return;

    setRequestData((current) => {
      const currentRequests = current.userId === userId ? current.requests : [];
      return {
        userId,
        requests: [request, ...currentRequests.filter((item) => item.id !== request.id)]
          .sort((a, b) => b.id - a.id)
      };
    });
    setError(null);
  }, [isCitizen, userId]);

  useEffect(() => {
    if (authLoading || !isCitizen || !userId) return;
    let active = true;
    const version = ++requestVersion.current;
    fetchCitizenRequests(userId)
      .then((requests) => {
        if (!active || version !== requestVersion.current) return;
        setRequestData({ userId, requests });
        setError(null);
      })
      .catch((requestError) => {
        if (active && version === requestVersion.current) setError(requestError);
      })
      .finally(() => {
        if (active && version === requestVersion.current) setLoadedUserId(userId);
      });

    return () => { active = false; };
  }, [authLoading, isCitizen, pathname, userId]);

  useEffect(() => {
    if (authLoading || !isCitizen) return undefined;

    const refresh = () => { refreshRequests(); };
    const unsubscribers = [
      subscribe('ASSISTANCE_REQUEST_CREATED', refresh),
      subscribe('ASSISTANCE_ACKNOWLEDGED', refresh),
      subscribe('ASSISTANCE_DISPATCHED', refresh),
      subscribe('ASSISTANCE_VERIFIED', refresh),
      subscribe('ASSISTANCE_STATUS_UPDATED', refresh)
    ];

    return () => unsubscribers.forEach((unsubscribe) => unsubscribe());
  }, [authLoading, isCitizen, refreshRequests, subscribe]);

  const requests = requestData.userId === userId ? requestData.requests : EMPTY_REQUESTS;
  const loading = isCitizen && !!userId && loadedUserId !== userId;
  const value = {
    requests,
    loading,
    error,
    refreshRequests,
    addRequest
  };

  return (
    <AssistanceRequestsContext.Provider value={value}>
      {children}
    </AssistanceRequestsContext.Provider>
  );
}

export function useAssistanceRequests() {
  const context = useContext(AssistanceRequestsContext);
  if (!context) {
    throw new Error('useAssistanceRequests must be used within an AssistanceRequestsProvider');
  }
  return context;
}