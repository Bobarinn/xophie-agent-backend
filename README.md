# Dental AI Operations Platform - FastAPI Backend

Operational Backend for a multi-tenant Dental AI Operations Platform (white-label SaaS). This FastAPI application provides a secure REST API for the Next.js dashboard with authentication, tenant isolation, and role-based access control.

## Features

- **Multi-tenant Architecture**: Complete tenant isolation using organization-based scoping
- **Authentication**: Supabase JWT verification with JWKS caching
- **RBAC**: Permission-based role system (owner, dentist, receptionist)
- **Supabase Integration**: PostgREST client wrappers for user-scoped and admin-scoped operations
- **Audit Logging**: Structured audit logs for all create/update/delete operations
- **OpenAPI Documentation**: Auto-generated API docs at `/docs`

## Tech Stack

- Python 3.11+
- FastAPI
- Pydantic v2
- httpx (AsyncClient)
- pyjwt (JWT verification)
- Supabase (Auth + PostgREST)

## Setup

### 1. Prerequisites

- Python 3.11 or higher
- Supabase project with configured schema
- Environment variables (see `.env.example`)

### 2. Install Dependencies

```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Environment Configuration

Copy `.env.example` to `.env` and fill in your Supabase credentials:

```bash
cp .env.example .env
```

Required environment variables:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
SUPABASE_JWKS_URL=https://your-project.supabase.co/.well-known/jwks.json
APP_ENV=development
CORS_ORIGINS=http://localhost:3000,http://localhost:3001
```

Optional:
```env
OPENAI_API_KEY=your-openai-key  # For knowledge base embeddings
```

### 4. Run the Application

```bash
# Development server with auto-reload
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Production server
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The API will be available at:
- API: http://localhost:8000
- Docs: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## Project Structure

```
app/
├── main.py                 # FastAPI app initialization
├── config.py              # Environment settings
├── auth/
│   ├── jwt.py            # JWKS verification and caching
│   └── deps.py           # Authentication dependencies
├── rbac/
│   ├── permissions.py    # Permission constants
│   └── roles.py         # Role → permissions mapping
├── supabase/
│   └── client.py        # PostgREST client wrappers
├── routers/
│   ├── health.py        # Health check and /me endpoint
│   ├── organization.py  # Organization management
│   ├── users.py         # User management
│   ├── agents.py        # AI agent configuration
│   ├── providers.py     # Provider management
│   ├── patients.py       # Patient management
│   ├── appointments.py  # Appointment management
│   └── knowledge_base.py # Knowledge base management
├── schemas/
│   ├── organization.py
│   ├── user.py
│   ├── agent.py
│   ├── provider.py
│   ├── patient.py
│   ├── appointment.py
│   ├── knowledge_base.py
│   └── health.py
└── utils/
    ├── logging.py       # Audit logging
    └── pagination.py    # Pagination helpers
```

## API Endpoints

### Health / Meta
- `GET /health` - Health check
- `GET /me` - Current user info

### Organization
- `POST /org/onboard` - Create organization and assign caller as owner
- `GET /org` - Get current organization
- `PATCH /org` - Update organization

### Users
- `GET /users` - List users (paginated)
- `POST /users/invite` - Invite user to organization
- `PATCH /users/{user_id}/role` - Update user role

### Agents
- `GET /agents` - List agents
- `GET /agents/{agent_id}` - Get agent
- `POST /agents` - Create agent
- `PATCH /agents/{agent_id}` - Update agent

### Providers
- `GET /providers` - List providers
- `POST /providers` - Create provider
- `PATCH /providers/{provider_id}` - Update provider
- `DELETE /providers/{provider_id}` - Delete provider

### Patients
- `GET /patients?search=...` - List patients (with search)
- `GET /patients/{patient_id}` - Get patient
- `POST /patients` - Create patient
- `PATCH /patients/{patient_id}` - Update patient

### Appointments
- `GET /appointments?date=YYYY-MM-DD` - List appointments
- `GET /appointments/{appointment_id}` - Get appointment
- `POST /appointments` - Create appointment (conflict check)
- `PATCH /appointments/{appointment_id}` - Update appointment
- `POST /appointments/{appointment_id}/cancel` - Cancel appointment

### Knowledge Base
- `GET /knowledge-base/search?query=...` - Search knowledge base
- `POST /knowledge-base/upload` - Create knowledge base entry
- `DELETE /knowledge-base/{id}` - Delete knowledge base entry

## Authentication

All endpoints (except `/health`) require authentication via Bearer token:

```bash
Authorization: Bearer <supabase_access_token>
```

The server:
1. Verifies JWT signature using Supabase JWKS
2. Extracts user_id from token
3. Loads profile to get organization_id and role
4. Enforces permissions based on role

## Manual Testing Checklist

### 1. Health Check
```bash
curl http://localhost:8000/health
```

### 2. Get Current User (requires auth)
```bash
curl -H "Authorization: Bearer <token>" http://localhost:8000/me
```

### 3. Onboard Organization
```bash
curl -X POST http://localhost:8000/org/onboard \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"name": "Test Clinic", "timezone": "America/New_York"}'
```

### 4. List Agents
```bash
curl -H "Authorization: Bearer <token>" http://localhost:8000/agents
```

### 5. Create Patient
```bash
curl -X POST http://localhost:8000/patients \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "full_name": "John Doe",
    "date_of_birth": "1990-01-01",
    "phone": "+1234567890",
    "email": "john@example.com"
  }'
```

### 6. Create Appointment
```bash
curl -X POST http://localhost:8000/appointments \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "patient_id": "<patient_uuid>",
    "provider_id": "<provider_uuid>",
    "appointment_date": "2024-12-25",
    "appointment_time": "10:00:00",
    "service_type": "cleaning"
  }'
```

## Supabase Schema Requirements

Ensure your Supabase database has the following tables:
- `organizations`
- `profiles`
- `agents`
- `providers`
- `patients`
- `appointments`
- `knowledge_base`

See `instruction.md` for detailed schema definitions.

## Security Notes

- **Never trust client-provided organization_id**: Always derive from authenticated user's profile
- **RLS Policies**: Ensure Supabase RLS policies are configured correctly
- **Service Role Key**: Only used for privileged operations (invites, onboarding)
- **CORS**: Configured via `CORS_ORIGINS` environment variable
- **Audit Logging**: All mutations are logged with user context

## Development

### Running Tests
```bash
# TODO: Add pytest tests
pytest
```

### Code Formatting
```bash
# TODO: Add black/formatter config
black app/
```

### Type Checking
```bash
mypy app/
```

## Troubleshooting

### JWT Verification Fails
- Check `SUPABASE_JWKS_URL` is correct
- Verify JWT token is valid and not expired
- Ensure Supabase project is accessible

### Organization Not Found
- User must belong to an organization
- Run `/org/onboard` first for new users

### Permission Denied
- Check user's role has required permissions
- See `app/rbac/roles.py` for permission mappings

### Supabase Connection Errors
- Verify `SUPABASE_URL` and keys are correct
- Check network connectivity
- Ensure RLS policies allow access

## License

Proprietary - Internal Use Only



source venv/bin/activate
python3 -m uvicorn app.main:app --reload

ngrok http --url=naturally-feasible-cat.ngrok-free.app 8000