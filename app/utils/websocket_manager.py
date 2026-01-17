"""WebSocket connection manager for real-time updates."""
import json
import asyncio
from typing import Dict, Set
from fastapi import WebSocket
from uuid import UUID


class ConnectionManager:
    """Manages WebSocket connections per organization and broadcasts messages."""

    def __init__(self):
        # Map: organization_id -> Set[WebSocket]
        self.connections: Dict[str, Set[WebSocket]] = {}
        # Map: location_id -> Set[WebSocket]
        self.location_connections: Dict[str, Set[WebSocket]] = {}
        # Map: WebSocket -> organization_id (for cleanup)
        self.websocket_org: Dict[WebSocket, str] = {}
        # Map: WebSocket -> location_id (optional)
        self.websocket_location: Dict[WebSocket, str] = {}

    async def connect(self, websocket: WebSocket, organization_id: str, location_id: str | None = None):
        """
        Add WebSocket connection to organization's connections.
        
        Note: websocket.accept() must be called BEFORE calling this method.
        """
        if organization_id not in self.connections:
            self.connections[organization_id] = set()
        
        self.connections[organization_id].add(websocket)
        self.websocket_org[websocket] = organization_id
        if location_id:
            if location_id not in self.location_connections:
                self.location_connections[location_id] = set()
            self.location_connections[location_id].add(websocket)
            self.websocket_location[websocket] = location_id

    def disconnect(self, websocket: WebSocket):
        """Remove WebSocket connection from organization's connections."""
        organization_id = self.websocket_org.pop(websocket, None)
        location_id = self.websocket_location.pop(websocket, None)
        if organization_id and organization_id in self.connections:
            self.connections[organization_id].discard(websocket)
            
            # Clean up empty organization sets
            if not self.connections[organization_id]:
                del self.connections[organization_id]
        if location_id and location_id in self.location_connections:
            self.location_connections[location_id].discard(websocket)
            if not self.location_connections[location_id]:
                del self.location_connections[location_id]

    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Send a message to a specific WebSocket connection."""
        try:
            await websocket.send_json(message)
        except Exception as e:
            # Connection closed or error
            print(f"Error sending message to WebSocket: {e}")
            self.disconnect(websocket)

    async def broadcast_to_organization(self, organization_id: str, message: dict):
        """Broadcast a message to all connections in an organization."""
        if organization_id not in self.connections:
            return

        # Create a copy of the set to avoid modification during iteration
        connections = list(self.connections[organization_id])
        
        # Send to all connections, removing failed ones
        disconnected = []
        for websocket in connections:
            try:
                await websocket.send_json(message)
            except Exception as e:
                print(f"Error broadcasting to WebSocket: {e}")
                disconnected.append(websocket)

        # Clean up disconnected websockets
        for websocket in disconnected:
            self.disconnect(websocket)

    async def broadcast_event(
        self,
        organization_id: str,
        event_type: str,
        data: dict,
        entity_type: str | None = None,
        entity_id: str | None = None,
        location_id: str | None = None,
        broadcast_scope: str = "organization",
    ):
        """
        Broadcast a structured event to an organization.
        
        Args:
            organization_id: Organization ID to broadcast to
            event_type: Type of event (e.g., 'appointment_created', 'patient_updated')
            data: Event data payload
            entity_type: Optional entity type (e.g., 'appointment', 'patient')
            entity_id: Optional entity ID
        """
        if location_id:
            data["location_id"] = location_id

        message = {
            "type": "event",
            "event": event_type,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "location_id": location_id,
            "data": data,
            "timestamp": asyncio.get_event_loop().time(),
        }
        if broadcast_scope == "location" and location_id:
            await self.broadcast_to_location(location_id, message)
        else:
            await self.broadcast_to_organization(organization_id, message)

    async def broadcast_to_location(self, location_id: str, message: dict):
        """Broadcast a message to all connections in a location."""
        if location_id not in self.location_connections:
            return
        connections = list(self.location_connections[location_id])
        disconnected = []
        for websocket in connections:
            try:
                await websocket.send_json(message)
            except Exception as e:
                print(f"Error broadcasting to WebSocket: {e}")
                disconnected.append(websocket)
        for websocket in disconnected:
            self.disconnect(websocket)

    def get_connection_count(self, organization_id: str) -> int:
        """Get the number of active connections for an organization."""
        return len(self.connections.get(organization_id, set()))


# Global connection manager instance
manager = ConnectionManager()

