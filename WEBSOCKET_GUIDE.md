# WebSocket Real-Time Updates - Frontend Integration Guide

This guide explains how to integrate real-time WebSocket updates into your frontend application.

## Overview

The backend provides a WebSocket endpoint (`/ws/updates`) that broadcasts real-time events to connected clients within the same organization. This enables live updates for:

- Appointment changes (created, updated, cancelled)
- Patient updates
- Provider updates
- Knowledge base changes
- Agent configuration updates
- Organization updates
- User profile updates
- Dashboard activity

## Table of Contents

1. [Connection Setup](#connection-setup)
2. [Authentication](#authentication)
3. [Message Format](#message-format)
4. [Event Types](#event-types)
5. [React Hook Example](#react-hook-example)
6. [Complete React Component Example](#complete-react-component-example)
7. [Error Handling](#error-handling)
8. [Best Practices](#best-practices)

---

## Connection Setup

### WebSocket URL

The WebSocket endpoint is available at:

```
ws://localhost:8000/ws/updates?token=YOUR_JWT_TOKEN
```

For production:
```
wss://api.yourdomain.com/ws/updates?token=YOUR_JWT_TOKEN
```

### Basic Connection

```typescript
const token = 'your-jwt-access-token';
const ws = new WebSocket(`ws://localhost:8000/ws/updates?token=${token}`);

ws.onopen = () => {
  console.log('WebSocket connected');
};

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  console.log('Received message:', message);
};

ws.onerror = (error) => {
  console.error('WebSocket error:', error);
};

ws.onclose = () => {
  console.log('WebSocket disconnected');
};
```

---

## Authentication

Authentication is done via the `token` query parameter. The token should be the same JWT access token used for REST API requests.

**Important**: 
- The token is validated on connection
- If the token is invalid or expired, the connection will be closed
- Users without an organization will be rejected
- Each organization's updates are isolated (users only receive events from their organization)

---

## Message Format

### Connection Message

When you first connect, you'll receive a connection confirmation:

```json
{
  "type": "connection",
  "status": "connected",
  "organization_id": "550e8400-e29b-41d4-a716-446655440000",
  "message": "Connected to real-time updates"
}
```

### Event Messages

All event messages follow this structure:

```typescript
interface EventMessage {
  type: "event";
  event: string;              // Event type (e.g., "appointment_created")
  entity_type: string | null; // Entity type (e.g., "appointment", "patient")
  entity_id: string | null;   // Entity ID (UUID)
  data: Record<string, any>;  // Event-specific data
  timestamp: number;          // Unix timestamp (seconds)
}
```

### Example Event Messages

**Appointment Created:**
```json
{
  "type": "event",
  "event": "appointment_created",
  "entity_type": "appointment",
  "entity_id": "660e8400-e29b-41d4-a716-446655440001",
  "data": {
    "appointment_id": "660e8400-e29b-41d4-a716-446655440001",
    "patient_id": "770e8400-e29b-41d4-a716-446655440002",
    "provider_id": "880e8400-e29b-41d4-a716-446655440003",
    "appointment_date": "2024-01-15",
    "appointment_time": "10:00:00",
    "service_type": "cleaning",
    "status": "scheduled"
  },
  "timestamp": 1705315200.0
}
```

**Appointment Updated:**
```json
{
  "type": "event",
  "event": "appointment_updated",
  "entity_type": "appointment",
  "entity_id": "660e8400-e29b-41d4-a716-446655440001",
  "data": {
    "appointment_id": "660e8400-e29b-41d4-a716-446655440001",
    "changes": ["status", "appointment_time"],
    "status": "cancelled"
  },
  "timestamp": 1705315300.0
}
```

**Patient Created:**
```json
{
  "type": "event",
  "event": "patient_created",
  "entity_type": "patient",
  "entity_id": "990e8400-e29b-41d4-a716-446655440004",
  "data": {
    "patient_id": "990e8400-e29b-41d4-a716-446655440004",
    "full_name": "Jane Doe",
    "email": "jane@example.com"
  },
  "timestamp": 1705315400.0
}
```

---

## Event Types

The following event types are currently supported:

### Appointments
- `appointment_created` - New appointment created
- `appointment_updated` - Appointment updated
- `appointment_cancelled` - Appointment cancelled

### Patients
- `patient_created` - New patient created
- `patient_updated` - Patient updated

### Providers
- `provider_created` - New provider created
- `provider_updated` - Provider updated
- `provider_deleted` - Provider deleted

### Knowledge Base
- `knowledge_base_created` - New KB entry created
- `knowledge_base_updated` - KB entry updated
- `knowledge_base_deleted` - KB entry deleted

### Agents
- `agent_created` - New agent created
- `agent_updated` - Agent configuration updated

### Organization
- `organization_updated` - Organization details updated (name, timezone, etc.)

### User Profiles
- `profile_created` - User profile created
- `profile_updated` - User profile updated (name, avatar, role, etc.)
- `user_role_updated` - User role changed within organization

### Dashboard
- `dashboard_update` - Dashboard metrics updated (triggered periodically or on significant changes)

---

## React Hook Example

Here's a reusable React hook for WebSocket connections:

```typescript
import { useEffect, useRef, useState, useCallback } from 'react';

interface EventMessage {
  type: 'connection' | 'event';
  event?: string;
  entity_type?: string | null;
  entity_id?: string | null;
  data?: Record<string, any>;
  timestamp?: number;
  status?: string;
  organization_id?: string;
  message?: string;
}

interface UseWebSocketOptions {
  token: string | null;
  onEvent?: (message: EventMessage) => void;
  onConnect?: () => void;
  onDisconnect?: () => void;
  onError?: (error: Event) => void;
  reconnect?: boolean;
  reconnectInterval?: number;
}

export function useWebSocket({
  token,
  onEvent,
  onConnect,
  onDisconnect,
  onError,
  reconnect = true,
  reconnectInterval = 3000,
}: UseWebSocketOptions) {
  const [isConnected, setIsConnected] = useState(false);
  const [lastMessage, setLastMessage] = useState<EventMessage | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const urlRef = useRef<string | null>(null);

  // Build WebSocket URL
  useEffect(() => {
    if (token) {
      const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsHost = process.env.NEXT_PUBLIC_WS_URL || 
        `${wsProtocol}//${window.location.host.replace(/^https?:\/\//, '')}`;
      urlRef.current = `${wsHost}/ws/updates?token=${token}`;
    }
  }, [token]);

  const connect = useCallback(() => {
    if (!token || !urlRef.current) {
      return;
    }

    // Close existing connection
    if (wsRef.current) {
      wsRef.current.close();
    }

    // Clear reconnect timeout
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }

    try {
      const ws = new WebSocket(urlRef.current);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('WebSocket connected');
        setIsConnected(true);
        onConnect?.();
      };

      ws.onmessage = (event) => {
        try {
          const message: EventMessage = JSON.parse(event.data);
          setLastMessage(message);

          if (message.type === 'event' && onEvent) {
            onEvent(message);
          } else if (message.type === 'connection') {
            console.log('WebSocket connection confirmed:', message);
          }
        } catch (error) {
          console.error('Failed to parse WebSocket message:', error);
        }
      };

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        onError?.(error);
      };

      ws.onclose = (event) => {
        console.log('WebSocket disconnected', event.code, event.reason);
        setIsConnected(false);
        onDisconnect?.();

        // Attempt to reconnect if enabled and not a policy violation (401)
        if (reconnect && event.code !== 1008 && token) {
          reconnectTimeoutRef.current = setTimeout(() => {
            console.log('Attempting to reconnect...');
            connect();
          }, reconnectInterval);
        }
      };
    } catch (error) {
      console.error('Failed to create WebSocket:', error);
    }
  }, [token, onEvent, onConnect, onDisconnect, onError, reconnect, reconnectInterval]);

  const disconnect = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setIsConnected(false);
  }, []);

  const sendPing = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send('ping');
    }
  }, []);

  // Connect on mount or when token changes
  useEffect(() => {
    if (token) {
      connect();
    } else {
      disconnect();
    }

    return () => {
      disconnect();
    };
  }, [token, connect, disconnect]);

  // Keep-alive ping (optional)
  useEffect(() => {
    if (!isConnected) return;

    const pingInterval = setInterval(() => {
      sendPing();
    }, 30000); // Ping every 30 seconds

    return () => clearInterval(pingInterval);
  }, [isConnected, sendPing]);

  return {
    isConnected,
    lastMessage,
    connect,
    disconnect,
    sendPing,
  };
}
```

---

## Complete React Component Example

Here's a complete example of using the WebSocket hook in a dashboard component:

```typescript
import React, { useState, useEffect } from 'react';
import { useWebSocket } from './hooks/useWebSocket';

interface Appointment {
  appointment_id: string;
  patient_id: string;
  provider_id: string;
  appointment_date: string;
  appointment_time: string;
  service_type: string;
  status: string;
}

function Dashboard({ token, currentUserId }: { token: string; currentUserId: string }) {
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [notification, setNotification] = useState<string | null>(null);

  const handleEvent = (message: any) => {
    switch (message.event) {
      case 'appointment_created':
        // Add new appointment to list
        setAppointments((prev) => [message.data, ...prev]);
        setNotification(`New appointment: ${message.data.service_type} on ${message.data.appointment_date}`);
        break;

      case 'appointment_updated':
        // Update existing appointment
        setAppointments((prev) =>
          prev.map((apt) =>
            apt.appointment_id === message.entity_id
              ? { ...apt, ...message.data }
              : apt
          )
        );
        setNotification(`Appointment updated`);
        break;

      case 'appointment_cancelled':
        // Remove or mark as cancelled
        setAppointments((prev) =>
          prev.map((apt) =>
            apt.appointment_id === message.entity_id
              ? { ...apt, status: 'cancelled' }
              : apt
          )
        );
        setNotification(`Appointment cancelled`);
        break;

      case 'patient_created':
        setNotification(`New patient: ${message.data.full_name}`);
        break;

      case 'agent_updated':
        setNotification(`Agent configuration updated: ${message.data.agent_name}`);
        // Refresh agent list or update specific agent in state
        break;

      case 'organization_updated':
        setNotification(`Organization settings updated`);
        // Refresh organization data
        break;

      case 'profile_updated':
        // If it's the current user's profile, update user context
        if (message.entity_id === currentUserId) {
          setNotification('Your profile has been updated');
          // Refresh user profile data
        } else {
          setNotification(`User profile updated`);
        }
        break;

      case 'user_role_updated':
        setNotification(`User role changed: ${message.data.old_role} → ${message.data.new_role}`);
        // Refresh user list if open
        break;

      default:
        console.log('Unhandled event:', message.event);
    }

    // Clear notification after 5 seconds
    setTimeout(() => setNotification(null), 5000);
  };

  const { isConnected, lastMessage } = useWebSocket({
    token,
    onEvent: handleEvent,
    onConnect: () => {
      console.log('Real-time updates connected');
    },
    onDisconnect: () => {
      console.log('Real-time updates disconnected');
    },
    onError: (error) => {
      console.error('WebSocket error:', error);
    },
    reconnect: true,
  });

  // Fetch initial appointments
  useEffect(() => {
    async function fetchAppointments() {
      const response = await fetch('http://localhost:8000/appointments', {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });
      const data = await response.json();
      setAppointments(data);
    }
    fetchAppointments();
  }, [token]);

  return (
    <div>
      <div style={{ padding: '1rem', background: isConnected ? '#4caf50' : '#f44336', color: 'white' }}>
        Status: {isConnected ? 'Connected' : 'Disconnected'}
      </div>

      {notification && (
        <div
          style={{
            position: 'fixed',
            top: '20px',
            right: '20px',
            padding: '1rem',
            background: '#2196f3',
            color: 'white',
            borderRadius: '4px',
            zIndex: 1000,
          }}
        >
          {notification}
        </div>
      )}

      <h2>Appointments</h2>
      <ul>
        {appointments.map((apt) => (
          <li key={apt.appointment_id}>
            {apt.appointment_date} {apt.appointment_time} - {apt.service_type} ({apt.status})
          </li>
        ))}
      </ul>
    </div>
  );
}

export default Dashboard;
```

---

## Error Handling

### Connection Errors

```typescript
const { isConnected } = useWebSocket({
  token,
  onError: (error) => {
    // Handle connection errors
    console.error('WebSocket error:', error);
    // You might want to show a toast notification or update UI
  },
});
```

### Authentication Errors

If authentication fails, the WebSocket will close with code 1008 (Policy Violation). The hook will not attempt to reconnect in this case.

```typescript
ws.onclose = (event) => {
  if (event.code === 1008) {
    // Authentication failed - token might be expired
    // Redirect to login or refresh token
    console.error('WebSocket authentication failed');
    // handleAuthError();
  }
};
```

### Reconnection Strategy

The hook includes automatic reconnection with exponential backoff:

```typescript
const { connect, disconnect } = useWebSocket({
  token,
  reconnect: true,
  reconnectInterval: 3000, // 3 seconds
});
```

---

## Best Practices

### 1. Token Management

- Always use a valid, non-expired JWT token
- Refresh the token before it expires and reconnect with the new token
- Store the token securely (httpOnly cookies or secure storage)

```typescript
useEffect(() => {
  // Refresh token periodically
  const tokenRefreshInterval = setInterval(async () => {
    const newToken = await refreshToken();
    // Reconnect with new token
    disconnect();
    // Update token and reconnect will happen automatically
  }, 50 * 60 * 1000); // Refresh every 50 minutes

  return () => clearInterval(tokenRefreshInterval);
}, []);
```

### 2. Connection Lifecycle

- Connect when the component mounts and user is authenticated
- Disconnect when component unmounts or user logs out
- Handle reconnection gracefully

### 3. Message Handling

- Filter events by type to update the correct state
- Debounce rapid updates if needed
- Validate message structure before processing

### 4. Performance

- Only subscribe to events you need
- Use React.memo to prevent unnecessary re-renders
- Consider using a state management library (Redux, Zustand) for complex state updates

### 5. User Experience

- Show connection status indicator
- Display notifications for important events
- Handle offline scenarios gracefully
- Sync data on reconnection if needed

---

## TypeScript Types

For type safety, define these types in your project:

```typescript
// WebSocket Message Types
export interface ConnectionMessage {
  type: 'connection';
  status: 'connected';
  organization_id: string;
  message: string;
}

export interface EventMessage {
  type: 'event';
  event: string;
  entity_type: string | null;
  entity_id: string | null;
  data: Record<string, any>;
  timestamp: number;
}

export type WebSocketMessage = ConnectionMessage | EventMessage;

// Event Data Types
export interface AppointmentEventData {
  appointment_id: string;
  patient_id?: string;
  provider_id?: string;
  appointment_date?: string;
  appointment_time?: string;
  service_type?: string;
  status?: string;
  changes?: string[]; // For update events
}

export interface PatientEventData {
  patient_id: string;
  full_name?: string;
  email?: string;
  phone?: string;
}

export interface ProviderEventData {
  provider_id: string;
  name?: string;
  service_types?: string[];
}

export interface KnowledgeBaseEventData {
  id: string;
  topic?: string;
  content?: string;
}

export interface AgentEventData {
  agent_id: string;
  agent_name?: string;
  system_prompt?: string;
  first_message?: string;
  voice_id?: string | null;
  office_name?: string;
}

export interface OrganizationEventData {
  organization_id: string;
  name?: string;
  timezone?: string;
  changes?: string[]; // For update events
}

export interface ProfileEventData {
  id: string;
  full_name?: string;
  role?: string;
  avatar_url?: string | null;
  organization_id?: string | null;
  changes?: string[]; // For update events
}

export interface UserRoleEventData {
  user_id: string;
  old_role: string;
  new_role: string;
  updated_by?: string; // User ID who made the change
}
```

---

## Testing

### Manual Testing

1. Open browser DevTools → Network → WS
2. Connect to WebSocket endpoint
3. Perform actions in another tab (create appointment, etc.)
4. Observe events in the WebSocket messages

### Example Test Script

```typescript
// test-websocket.ts
const token = 'your-test-token';
const ws = new WebSocket(`ws://localhost:8000/ws/updates?token=${token}`);

ws.onopen = () => {
  console.log('✅ Connected');
};

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  console.log('📨 Message:', message);
};

ws.onerror = (error) => {
  console.error('❌ Error:', error);
};

ws.onclose = (event) => {
  console.log('🔌 Closed:', event.code, event.reason);
};
```

---

## Troubleshooting

### Connection Fails

1. **Check token**: Ensure the token is valid and not expired
2. **Check URL**: Verify the WebSocket URL is correct (ws:// for HTTP, wss:// for HTTPS)
3. **Check CORS**: Ensure WebSocket connections are allowed
4. **Check network**: Verify network connectivity and firewall settings

### No Messages Received

1. **Verify connection**: Check that `isConnected` is `true`
2. **Check organization**: Ensure you belong to an organization
3. **Test events**: Create/update resources in another tab to trigger events
4. **Check server logs**: Verify events are being broadcast on the server

### Reconnection Issues

1. **Token expiration**: Ensure token is refreshed before reconnection
2. **Backoff strategy**: Adjust reconnect interval if too frequent
3. **Error codes**: Check close codes to understand disconnection reason

---

## Advanced Usage

### Event Filtering

Filter events client-side based on your needs:

```typescript
const handleEvent = (message: EventMessage) => {
  // Only handle appointment events
  if (message.entity_type === 'appointment') {
    switch (message.event) {
      case 'appointment_created':
        // Handle creation
        break;
      // ... other appointment events
    }
  }
};
```

### State Synchronization

Sync state on reconnection:

```typescript
const { isConnected, connect } = useWebSocket({
  token,
  onConnect: async () => {
    // Re-fetch data to ensure sync
    await fetchAppointments();
    await fetchPatients();
  },
});
```

### Multiple Connections

For different event types, you could create multiple connections (though one is usually sufficient):

```typescript
// Not recommended - one connection handles all events
// Better to filter events client-side
```

---

**Last Updated:** 2024-12-30  
**WebSocket Endpoint:** `/ws/updates`  
**Protocol:** WebSocket (ws:// or wss://)

