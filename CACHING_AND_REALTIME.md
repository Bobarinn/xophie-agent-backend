# Backend Caching with Real-Time Updates

This document explains how the backend implements caching while maintaining real-time updates via WebSocket.

## Architecture Overview

The system uses a **cache-aside with write-through invalidation** pattern:

```
┌─────────────┐     GET      ┌─────────────┐
│   Frontend  │ ────────────>│   Backend   │
│             │              │             │
│  ┌───────┐  │              │  ┌───────┐  │
│  │ State │  │              │  │ Cache │──┼──> Hit? Return cached
│  └───────┘  │              │  └───────┘  │
│             │              │      │      │
│             │              │      v      │
│             │              │  ┌───────┐  │
│             │              │  │  DB   │──┼──> Miss? Query DB, cache result
│             │              │  └───────┘  │
└─────────────┘              └─────────────┘

┌─────────────┐   POST/PATCH  ┌─────────────┐
│   Frontend  │ ─────────────>│   Backend   │
│             │               │             │
│             │  WebSocket    │  1. Update DB
│             │<──────────────│  2. Invalidate cache
│             │               │  3. Broadcast WebSocket event
└─────────────┘               └─────────────┘
```

## How It Works

### 1. GET Requests (Read Operations)

- Backend checks cache first
- If cache hit: return cached data immediately (fast)
- If cache miss: query database, cache result, return to client

### 2. POST/PATCH/DELETE Requests (Write Operations)

When data changes, the backend:
1. **Updates the database**
2. **Invalidates related cache entries** (so next read gets fresh data)
3. **Broadcasts WebSocket event** (so frontend can update in real-time)

### 3. WebSocket Events (Real-Time Updates)

The frontend receives WebSocket events for all data changes. This allows:
- Immediate UI updates without polling
- Collaborative features (multiple users see changes instantly)
- The frontend can either:
  - **Refetch data** from the API (cache will be fresh due to invalidation)
  - **Update local state** directly from the WebSocket event payload

## Cache TTL (Time-To-Live)

Different entities have different cache durations based on their volatility:

| Entity Type | TTL | Description |
|-------------|-----|-------------|
| organization | 10 min | Rarely changes |
| agents | 5 min | Infrequent updates |
| providers | 5 min | Infrequent updates |
| patients | 2 min | May change more frequently |
| appointments | 1 min | Frequently accessed/changed |
| calls | 1 min | Real-time updates needed |
| phone_numbers | 10 min | Rarely changes |
| users | 5 min | Infrequent updates |
| knowledge_base | 5 min | Document-based, rarely changes |
| analytics | 5 min | Aggregated data |

## Frontend Integration

### Option 1: Refetch on WebSocket Event (Recommended)

This is the simplest and most reliable approach:

```typescript
// React example with React Query
import { useQueryClient } from '@tanstack/react-query';

function useRealtimeSync() {
  const queryClient = useQueryClient();
  
  useEffect(() => {
    const ws = new WebSocket('wss://your-api.com/ws/updates');
    
    ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      
      // Invalidate React Query cache based on event type
      switch (data.event_type) {
        case 'agent_created':
        case 'agent_updated':
        case 'agent_deleted':
          queryClient.invalidateQueries(['agents']);
          break;
          
        case 'provider_created':
        case 'provider_updated':
        case 'provider_deleted':
          queryClient.invalidateQueries(['providers']);
          break;
          
        case 'patient_created':
        case 'patient_updated':
          queryClient.invalidateQueries(['patients']);
          break;
          
        case 'appointment_created':
        case 'appointment_updated':
        case 'appointment_cancelled':
          queryClient.invalidateQueries(['appointments']);
          // Also invalidate analytics since counts changed
          queryClient.invalidateQueries(['analytics']);
          break;
          
        case 'call_created':
        case 'call_updated':
          queryClient.invalidateQueries(['calls']);
          queryClient.invalidateQueries(['analytics']);
          break;
          
        case 'organization_updated':
          queryClient.invalidateQueries(['organization']);
          break;
          
        case 'user_role_updated':
        case 'avatar_updated':
        case 'profile_updated':
          queryClient.invalidateQueries(['users']);
          break;
          
        case 'knowledge_base_file_uploaded':
        case 'knowledge_base_updated':
        case 'knowledge_base_deleted':
        case 'knowledge_base_document_deleted':
          queryClient.invalidateQueries(['knowledge-base']);
          break;
      }
    };
    
    return () => ws.close();
  }, [queryClient]);
}
```

### Option 2: Direct State Update from WebSocket

For more immediate updates, you can update local state directly:

```typescript
// Zustand store example
import { create } from 'zustand';

interface Agent {
  agent_id: string;
  agent_name: string;
  office_name: string;
  system_prompt: string;
  first_message: string;
}

interface AgentsStore {
  agents: Agent[];
  setAgents: (agents: Agent[]) => void;
  addAgent: (agent: Agent) => void;
  updateAgent: (agentId: string, data: Partial<Agent>) => void;
  removeAgent: (agentId: string) => void;
}

const useAgentsStore = create<AgentsStore>((set) => ({
  agents: [],
  setAgents: (agents) => set({ agents }),
  addAgent: (agent) => set((state) => ({ 
    agents: [agent, ...state.agents] 
  })),
  updateAgent: (agentId, data) => set((state) => ({
    agents: state.agents.map((a) => 
      a.agent_id === agentId ? { ...a, ...data } : a
    )
  })),
  removeAgent: (agentId) => set((state) => ({
    agents: state.agents.filter((a) => a.agent_id !== agentId)
  })),
}));

// WebSocket handler
function handleWebSocketMessage(event: MessageEvent) {
  const data = JSON.parse(event.data);
  const store = useAgentsStore.getState();
  
  switch (data.event_type) {
    case 'agent_created':
      // Full data is in the event payload
      store.addAgent({
        agent_id: data.data.agent_id,
        agent_name: data.data.agent_name,
        office_name: data.data.office_name,
        system_prompt: data.data.system_prompt,
        first_message: data.data.first_message,
      });
      break;
      
    case 'agent_updated':
      store.updateAgent(data.data.agent_id, data.data);
      break;
      
    case 'agent_deleted':
      store.removeAgent(data.data.agent_id);
      break;
  }
}
```

### Option 3: Hybrid Approach (Recommended for Production)

Combine both approaches:
1. Update local state immediately from WebSocket for instant UI feedback
2. Refetch in background to ensure data consistency

```typescript
import { useQueryClient } from '@tanstack/react-query';

function handleWebSocketMessage(event: MessageEvent) {
  const data = JSON.parse(event.data);
  const queryClient = useQueryClient();
  
  // 1. Optimistic update for instant feedback
  if (data.event_type === 'agent_updated') {
    queryClient.setQueryData(['agents'], (old: Agent[] | undefined) => {
      if (!old) return old;
      return old.map((agent) =>
        agent.agent_id === data.data.agent_id
          ? { ...agent, ...data.data }
          : agent
      );
    });
  }
  
  // 2. Background refetch for consistency
  // Will use fresh data from server (cache was invalidated)
  queryClient.invalidateQueries(['agents'], { 
    refetchType: 'none' // Don't refetch immediately
  });
  
  // Refetch after a short delay
  setTimeout(() => {
    queryClient.invalidateQueries(['agents']);
  }, 1000);
}
```

## WebSocket Event Format

All WebSocket events follow this structure:

```typescript
interface WebSocketEvent {
  event_type: string;      // e.g., 'agent_created', 'appointment_cancelled'
  entity_type: string;     // e.g., 'agent', 'appointment'
  entity_id: string;       // UUID of the affected entity
  organization_id: string; // UUID of the organization
  data: Record<string, any>; // Event-specific payload
  timestamp: string;       // ISO 8601 timestamp
}
```

### Common Event Types

| Event Type | Entity Type | Description |
|------------|-------------|-------------|
| `agent_created` | agent | New agent created |
| `agent_updated` | agent | Agent modified |
| `provider_created` | provider | New provider created |
| `provider_updated` | provider | Provider modified |
| `provider_deleted` | provider | Provider deleted |
| `patient_created` | patient | New patient created |
| `patient_updated` | patient | Patient modified |
| `appointment_created` | appointment | New appointment created |
| `appointment_updated` | appointment | Appointment modified |
| `appointment_cancelled` | appointment | Appointment cancelled |
| `call_created` | call | New call started |
| `call_updated` | call | Call status changed |
| `organization_updated` | organization | Org settings changed |
| `user_role_updated` | profile | User role changed |
| `avatar_updated` | profile | User avatar changed |
| `profile_created` | profile | New profile created |
| `profile_updated` | profile | Profile modified |
| `knowledge_base_file_uploaded` | knowledge_base | File uploaded |
| `knowledge_base_updated` | knowledge_base | Entry modified |
| `knowledge_base_deleted` | knowledge_base | Entry deleted |
| `knowledge_base_document_deleted` | knowledge_base_document | Document deleted |

## Best Practices

### 1. Always Listen to WebSocket Events

Even if you're using polling, WebSocket events provide immediate updates:

```typescript
// Don't do this (polling only)
useQuery(['agents'], fetchAgents, { refetchInterval: 5000 });

// Do this (WebSocket + polling as fallback)
const { data } = useQuery(['agents'], fetchAgents, { 
  refetchInterval: 30000 // Longer interval as fallback
});

useEffect(() => {
  // WebSocket for immediate updates
  const ws = setupWebSocket();
  ws.onmessage = (e) => {
    if (e.data.event_type.startsWith('agent_')) {
      queryClient.invalidateQueries(['agents']);
    }
  };
  return () => ws.close();
}, []);
```

### 2. Handle Reconnection

WebSocket connections can drop. Handle reconnection gracefully:

```typescript
function useWebSocket() {
  const [ws, setWs] = useState<WebSocket | null>(null);
  const queryClient = useQueryClient();
  
  useEffect(() => {
    let reconnectTimeout: NodeJS.Timeout;
    
    function connect() {
      const socket = new WebSocket('wss://api.example.com/ws/updates');
      
      socket.onopen = () => {
        console.log('WebSocket connected');
        // Refetch all data on reconnect to ensure sync
        queryClient.invalidateQueries();
      };
      
      socket.onclose = () => {
        console.log('WebSocket disconnected, reconnecting...');
        reconnectTimeout = setTimeout(connect, 3000);
      };
      
      socket.onerror = (error) => {
        console.error('WebSocket error:', error);
        socket.close();
      };
      
      setWs(socket);
    }
    
    connect();
    
    return () => {
      clearTimeout(reconnectTimeout);
      ws?.close();
    };
  }, [queryClient]);
  
  return ws;
}
```

### 3. Debounce Rapid Updates

If multiple updates happen quickly, debounce refetches:

```typescript
import { debounce } from 'lodash';

const debouncedInvalidate = debounce((queryClient, key) => {
  queryClient.invalidateQueries([key]);
}, 300);

ws.onmessage = (event) => {
  const data = JSON.parse(event.data);
  
  if (data.event_type.startsWith('appointment_')) {
    debouncedInvalidate(queryClient, 'appointments');
  }
};
```

### 4. Show Loading States

When refetching after WebSocket event, show appropriate loading states:

```typescript
function AgentsList() {
  const { data, isFetching } = useQuery(['agents'], fetchAgents);
  
  return (
    <div>
      {isFetching && <RefreshIndicator />} {/* Show spinner during refetch */}
      {data?.map((agent) => (
        <AgentCard key={agent.agent_id} agent={agent} />
      ))}
    </div>
  );
}
```

## Troubleshooting

### Stale Data After Update

If you see stale data after an update:
1. Check that the backend is invalidating the correct cache keys
2. Verify WebSocket connection is active
3. Ensure the frontend is listening to the correct event types

### Cache Not Invalidating

Check the backend logs for cache invalidation messages:
```
Cache invalidated for agents in org {org_id}: 2 entries
```

### WebSocket Events Not Received

1. Check browser DevTools Network tab for WebSocket connection
2. Verify authentication token is valid
3. Check for CORS issues
4. Ensure the organization ID matches

## Summary

The caching system provides:

1. **Fast reads** - Cached responses reduce database load
2. **Immediate consistency** - Cache invalidation on writes ensures fresh data
3. **Real-time updates** - WebSocket events enable instant UI updates
4. **Scalability** - Reduced database queries improve performance

The frontend should:
1. **Listen to WebSocket events** for real-time updates
2. **Invalidate queries** when events are received
3. **Handle reconnection** gracefully
4. **Show loading states** during refetches



