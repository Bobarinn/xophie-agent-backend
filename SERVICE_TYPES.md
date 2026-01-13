# Service Types API Documentation

This document describes how to use the service types feature in the frontend.

## Overview

Service types define the services your dental practice offers, including:
- **Duration** - How long the appointment takes
- **Booking rules** - Minimum notice, consultation requirements
- **Patient instructions** - Pre-appointment preparation
- **Visual customization** - Colors for calendar display

---

## Provider Integration

Providers now reference service types via `service_type_ids` (UUID array).

### Provider Schema Changes

```typescript
interface Provider {
  provider_id: string;
  organization_id: string;
  name: string;
  
  // NEW: Array of service_type_id UUIDs
  service_type_ids: string[];
  
  // NEW: Expanded service type details (auto-populated by backend)
  service_types: ProviderServiceType[];
  
  // DEPRECATED: Legacy text-based service types (for migration)
  service_types_legacy?: string[];
  
  working_hours: Record<string, DaySchedule>;
  created_at: string;
}

interface ProviderServiceType {
  service_type_id: string;
  name: string;
  duration_minutes: number;
  color: string | null;
}
```

### Creating/Updating Providers

When creating or updating providers, pass `service_type_ids`:

```typescript
// Create provider
const response = await api.post('/providers', {
  name: "Dr. Smith",
  service_type_ids: [
    "550e8400-e29b-41d4-a716-446655440001",
    "550e8400-e29b-41d4-a716-446655440002",
  ],
  working_hours: {
    monday: { start: "09:00", end: "17:00" },
    // ...
  },
});

// Update provider service types
const response = await api.patch(`/providers/${providerId}`, {
  service_type_ids: [
    "550e8400-e29b-41d4-a716-446655440001",
    "550e8400-e29b-41d4-a716-446655440003",
  ],
});
```

### Migration Notes

1. The database migration adds `service_type_ids` column
2. Legacy `service_types` text array is renamed to `service_types_legacy`
3. After creating service types, migrate existing providers:
   - Match legacy text values to service type names
   - Update `service_type_ids` with matched UUIDs
4. Once migration is complete, drop `service_types_legacy` column

---

## Appointment Integration

Appointments now reference service types via `service_type_id` (single UUID).

### Appointment Schema Changes

```typescript
interface Appointment {
  appointment_id: string;
  organization_id: string;
  patient_id: string;
  provider_id: string;
  appointment_date: string;      // YYYY-MM-DD
  appointment_time: string;      // HH:MM:SS
  
  // NEW: UUID reference to service_types table
  service_type_id: string | null;
  
  // NEW: Expanded service type details (auto-populated by backend)
  service_type: AppointmentServiceType | null;
  
  // DEPRECATED: Legacy text-based service type (for migration)
  service_type_legacy?: string;
  
  agent_id: string | null;
  status: 'scheduled' | 'confirmed' | 'completed' | 'cancelled' | 'no_show';
  created_at: string;
}

interface AppointmentServiceType {
  service_type_id: string;
  name: string;
  duration_minutes: number;
  color: string | null;
  preparation_instructions: string | null;  // For patient reminders
}
```

### Creating Appointments

When creating appointments, pass `service_type_id`:

```typescript
const response = await api.post('/appointments', {
  patient_id: "patient-uuid",
  provider_id: "provider-uuid",
  appointment_date: "2026-01-20",
  appointment_time: "09:30:00",
  service_type_id: "service-type-uuid",  // Required
  agent_id: "agent-123",  // Optional
});
```

### Benefits

1. **Dynamic Duration** - Schedule blocks use service type's `duration_minutes`
2. **Patient Instructions** - Show `preparation_instructions` in confirmation emails
3. **Calendar Colors** - Use service type's `color` for visual distinction
4. **Consistent Data** - No more typos in service names

---

## API Endpoints

| Method | Endpoint | Description | Permissions |
|--------|----------|-------------|-------------|
| `GET` | `/service-types` | List all service types | All authenticated users |
| `GET` | `/service-types/summary` | Simplified list for dropdowns | All authenticated users |
| `GET` | `/service-types/{id}` | Get single service type | All authenticated users |
| `POST` | `/service-types` | Create service type | Owner, Receptionist |
| `PATCH` | `/service-types/{id}` | Update service type | Owner, Receptionist |
| `DELETE` | `/service-types/{id}` | Delete service type | Owner only |
| `POST` | `/service-types/reorder` | Reorder service types | Owner, Receptionist |

---

## Data Model

### ServiceType (Full)

```typescript
interface ServiceType {
  service_type_id: string;        // UUID
  organization_id: string;        // UUID
  name: string;                   // 2-100 chars
  description: string | null;     // Max 500 chars - for AI context
  duration_minutes: number;       // 5-480 minutes
  is_active: boolean;             // Active/inactive status
  display_order: number;          // UI ordering (lower = first)
  color: string | null;           // Hex color like "#4A90D9"
  requires_consultation: boolean; // Must have consultation first
  min_notice_hours: number;       // Minimum advance booking (0-720)
  max_per_day: number | null;     // Optional daily limit (1-100)
  preparation_instructions: string | null;  // Patient instructions (max 1000 chars)
  follow_up_days: number | null;  // Suggested follow-up interval (1-365)
  created_at: string;             // ISO datetime
  updated_at: string;             // ISO datetime
}
```

### ServiceTypeSummary (For Dropdowns)

```typescript
interface ServiceTypeSummary {
  service_type_id: string;
  name: string;
  duration_minutes: number;
  color: string | null;
  is_active: boolean;
}
```

### Create/Update Payloads

```typescript
interface ServiceTypeCreate {
  name: string;                   // Required, 2-100 chars
  description?: string;           // Optional, max 500 chars
  duration_minutes?: number;      // Default: 30, range: 5-480
  is_active?: boolean;            // Default: true
  display_order?: number;         // Default: 0
  color?: string;                 // Hex format: "#FF5733"
  requires_consultation?: boolean; // Default: false
  min_notice_hours?: number;      // Default: 0, max: 720
  max_per_day?: number;           // Optional, range: 1-100
  preparation_instructions?: string; // Optional, max 1000 chars
  follow_up_days?: number;        // Optional, range: 1-365
}

interface ServiceTypeUpdate {
  // All fields optional - only include what you're changing
  name?: string;
  description?: string;
  duration_minutes?: number;
  is_active?: boolean;
  display_order?: number;
  color?: string;
  requires_consultation?: boolean;
  min_notice_hours?: number;
  max_per_day?: number;
  preparation_instructions?: string;
  follow_up_days?: number;
}
```

---

## Frontend Implementation

### TanStack Query Hooks

```typescript
// lib/api.ts - Add to your API types
export interface ServiceType {
  service_type_id: string;
  organization_id: string;
  name: string;
  description: string | null;
  duration_minutes: number;
  is_active: boolean;
  display_order: number;
  color: string | null;
  requires_consultation: boolean;
  min_notice_hours: number;
  max_per_day: number | null;
  preparation_instructions: string | null;
  follow_up_days: number | null;
  created_at: string;
  updated_at: string;
}

export interface ServiceTypeSummary {
  service_type_id: string;
  name: string;
  duration_minutes: number;
  color: string | null;
  is_active: boolean;
}

// Query keys
export const queryKeys = {
  serviceTypes: ['service-types'] as const,
  serviceTypesSummary: ['service-types', 'summary'] as const,
  serviceType: (id: string) => ['service-types', id] as const,
};

// Hooks
export function useServiceTypes(includeInactive = false) {
  return useQuery({
    queryKey: [...queryKeys.serviceTypes, { includeInactive }],
    queryFn: async () => {
      const params = new URLSearchParams();
      if (includeInactive) params.set('include_inactive', 'true');
      const response = await api.get(`/service-types?${params}`);
      return response.data as ServiceType[];
    },
  });
}

export function useServiceTypesSummary() {
  return useQuery({
    queryKey: queryKeys.serviceTypesSummary,
    queryFn: async () => {
      const response = await api.get('/service-types/summary');
      return response.data as ServiceTypeSummary[];
    },
  });
}

export function useServiceType(id: string) {
  return useQuery({
    queryKey: queryKeys.serviceType(id),
    queryFn: async () => {
      const response = await api.get(`/service-types/${id}`);
      return response.data as ServiceType;
    },
    enabled: !!id,
  });
}

export function useCreateServiceType() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (data: ServiceTypeCreate) => {
      const response = await api.post('/service-types', data);
      return response.data as ServiceType;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.serviceTypes });
    },
  });
}

export function useUpdateServiceType() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, data }: { id: string; data: ServiceTypeUpdate }) => {
      const response = await api.patch(`/service-types/${id}`, data);
      return response.data as ServiceType;
    },
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: queryKeys.serviceTypes });
      queryClient.invalidateQueries({ queryKey: queryKeys.serviceType(id) });
    },
  });
}

export function useDeleteServiceType() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/service-types/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.serviceTypes });
    },
  });
}

export function useReorderServiceTypes() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (order: string[]) => {
      const response = await api.post('/service-types/reorder', order);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.serviceTypes });
    },
  });
}
```

### WebSocket Events

Listen for these events to keep UI in sync:

```typescript
// WebSocket event types
type ServiceTypeEvent =
  | { type: 'service_type_created'; data: { service_type_id: string; name: string; duration_minutes: number; color: string | null } }
  | { type: 'service_type_updated'; data: { service_type_id: string; name: string; duration_minutes: number; color: string | null; is_active: boolean; changes: string[] } }
  | { type: 'service_type_deleted'; data: { service_type_id: string } }
  | { type: 'service_types_reordered'; data: { order: string[] } };

// In your WebSocket handler
ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  
  if (message.type.startsWith('service_type')) {
    // Invalidate queries to refetch
    queryClient.invalidateQueries({ queryKey: queryKeys.serviceTypes });
    queryClient.invalidateQueries({ queryKey: queryKeys.serviceTypesSummary });
  }
};
```

### Zod Validation Schemas

```typescript
import { z } from 'zod';

// Hex color regex
const hexColorRegex = /^#[0-9A-Fa-f]{6}$/;

export const serviceTypeCreateSchema = z.object({
  name: z.string()
    .min(2, 'Name must be at least 2 characters')
    .max(100, 'Name must be 100 characters or less'),
  description: z.string()
    .max(500, 'Description must be 500 characters or less')
    .optional()
    .nullable(),
  duration_minutes: z.number()
    .min(5, 'Duration must be at least 5 minutes')
    .max(480, 'Duration must be 480 minutes (8 hours) or less')
    .default(30),
  is_active: z.boolean().default(true),
  display_order: z.number().min(0).default(0),
  color: z.string()
    .regex(hexColorRegex, 'Color must be a valid hex code (e.g., #FF5733)')
    .optional()
    .nullable(),
  requires_consultation: z.boolean().default(false),
  min_notice_hours: z.number()
    .min(0, 'Minimum notice cannot be negative')
    .max(720, 'Minimum notice cannot exceed 30 days (720 hours)')
    .default(0),
  max_per_day: z.number()
    .min(1, 'Maximum per day must be at least 1')
    .max(100, 'Maximum per day cannot exceed 100')
    .optional()
    .nullable(),
  preparation_instructions: z.string()
    .max(1000, 'Instructions must be 1000 characters or less')
    .optional()
    .nullable(),
  follow_up_days: z.number()
    .min(1, 'Follow-up days must be at least 1')
    .max(365, 'Follow-up days cannot exceed 365')
    .optional()
    .nullable(),
});

export const serviceTypeUpdateSchema = serviceTypeCreateSchema.partial();

export type ServiceTypeCreateInput = z.infer<typeof serviceTypeCreateSchema>;
export type ServiceTypeUpdateInput = z.infer<typeof serviceTypeUpdateSchema>;
```

---

## UI Components

### Service Types List

```tsx
function ServiceTypesList() {
  const { data: serviceTypes, isLoading } = useServiceTypes(true); // Include inactive
  const deleteMutation = useDeleteServiceType();
  
  if (isLoading) return <LoadingSpinner />;
  
  return (
    <div className="space-y-4">
      {serviceTypes?.map((st) => (
        <div 
          key={st.service_type_id}
          className={`p-4 border rounded-lg ${!st.is_active ? 'opacity-50' : ''}`}
          style={{ borderLeftColor: st.color || '#ccc', borderLeftWidth: 4 }}
        >
          <div className="flex justify-between items-start">
            <div>
              <h3 className="font-semibold">{st.name}</h3>
              <p className="text-sm text-gray-500">{st.description}</p>
              <div className="mt-2 flex gap-4 text-sm">
                <span>⏱ {st.duration_minutes} min</span>
                {st.requires_consultation && <span>📋 Consultation required</span>}
                {st.min_notice_hours > 0 && <span>⏰ {st.min_notice_hours}h notice</span>}
              </div>
            </div>
            <div className="flex gap-2">
              <Button variant="ghost" size="sm" onClick={() => openEditDialog(st)}>
                Edit
              </Button>
              <Button 
                variant="destructive" 
                size="sm"
                onClick={() => deleteMutation.mutate(st.service_type_id)}
              >
                Delete
              </Button>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
```

### Service Type Dropdown (for forms)

```tsx
function ServiceTypeSelect({ value, onChange }) {
  const { data: serviceTypes } = useServiceTypesSummary();
  
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger>
        <SelectValue placeholder="Select service type" />
      </SelectTrigger>
      <SelectContent>
        {serviceTypes?.map((st) => (
          <SelectItem key={st.service_type_id} value={st.service_type_id}>
            <div className="flex items-center gap-2">
              {st.color && (
                <div 
                  className="w-3 h-3 rounded-full" 
                  style={{ backgroundColor: st.color }}
                />
              )}
              <span>{st.name}</span>
              <span className="text-gray-400">({st.duration_minutes} min)</span>
            </div>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
```

### Drag-and-Drop Reordering

```tsx
import { DndContext, closestCenter } from '@dnd-kit/core';
import { SortableContext, verticalListSortingStrategy, useSortable } from '@dnd-kit/sortable';

function ReorderableServiceTypes() {
  const { data: serviceTypes } = useServiceTypes();
  const reorderMutation = useReorderServiceTypes();
  
  const handleDragEnd = (event) => {
    const { active, over } = event;
    if (!over || active.id === over.id) return;
    
    const oldIndex = serviceTypes.findIndex(st => st.service_type_id === active.id);
    const newIndex = serviceTypes.findIndex(st => st.service_type_id === over.id);
    
    const newOrder = arrayMove(serviceTypes, oldIndex, newIndex).map(st => st.service_type_id);
    reorderMutation.mutate(newOrder);
  };
  
  return (
    <DndContext collisionDetection={closestCenter} onDragEnd={handleDragEnd}>
      <SortableContext items={serviceTypes?.map(st => st.service_type_id) || []} strategy={verticalListSortingStrategy}>
        {serviceTypes?.map((st) => (
          <SortableServiceTypeItem key={st.service_type_id} serviceType={st} />
        ))}
      </SortableContext>
    </DndContext>
  );
}
```

---

## Field Usage Guide

| Field | UI Element | Notes |
|-------|------------|-------|
| `name` | Text input | Required, validate 2-100 chars |
| `description` | Textarea | Optional, show char count (max 500) |
| `duration_minutes` | Number input or slider | Show as "X hours Y minutes" for > 60 |
| `is_active` | Toggle switch | Gray out inactive in lists |
| `display_order` | Drag-and-drop | Use reorder endpoint |
| `color` | Color picker | Show preview, validate hex format |
| `requires_consultation` | Checkbox | Show warning icon when true |
| `min_notice_hours` | Number input | Show as "X hours" or "X days" |
| `max_per_day` | Number input | Optional, leave empty for unlimited |
| `preparation_instructions` | Textarea | Show to patient in booking confirmation |
| `follow_up_days` | Number input | Used for automated reminders |

---

## Common Presets

Provide these as quick-start templates:

```typescript
const serviceTypePresets = [
  {
    name: "Cleaning",
    description: "Regular dental cleaning and polishing. Includes plaque and tartar removal.",
    duration_minutes: 45,
    color: "#4A90D9",
    requires_consultation: false,
    min_notice_hours: 0,
    follow_up_days: 180,
  },
  {
    name: "Checkup",
    description: "Comprehensive dental examination including X-rays if needed.",
    duration_minutes: 30,
    color: "#28A745",
    requires_consultation: false,
    min_notice_hours: 0,
    follow_up_days: 180,
  },
  {
    name: "Root Canal",
    description: "Endodontic treatment to remove infected pulp tissue.",
    duration_minutes: 90,
    color: "#DC3545",
    requires_consultation: true,
    min_notice_hours: 48,
    preparation_instructions: "Take any prescribed antibiotics as directed. Eat before your appointment.",
    follow_up_days: 7,
  },
  {
    name: "Tooth Extraction",
    description: "Removal of a tooth, simple or surgical.",
    duration_minutes: 60,
    color: "#FFC107",
    requires_consultation: true,
    min_notice_hours: 24,
    preparation_instructions: "Do not eat or drink 6 hours before if sedation is planned.",
    follow_up_days: 3,
  },
  {
    name: "Whitening",
    description: "Professional teeth whitening treatment.",
    duration_minutes: 60,
    color: "#E0E0E0",
    requires_consultation: false,
    min_notice_hours: 0,
    preparation_instructions: "Avoid coffee, tea, and red wine 24 hours before.",
    follow_up_days: 365,
  },
];
```

---

## Error Handling

| Status | Meaning | UI Action |
|--------|---------|-----------|
| `409 Conflict` | Name already exists | Show "Name already in use" error |
| `404 Not Found` | Service type doesn't exist | Redirect to list, show toast |
| `400 Bad Request` | Validation failed | Show field-level errors |
| `403 Forbidden` | Not authorized | Show "Permission denied" toast |

---

## Best Practices

1. **Use summary endpoint for dropdowns** - Faster, less data
2. **Soft delete** - Set `is_active=false` instead of deleting
3. **Cache invalidation** - Listen to WebSocket events
4. **Color accessibility** - Ensure sufficient contrast for text on colored backgrounds
5. **Duration display** - Show "1h 30m" instead of "90 minutes" for readability

