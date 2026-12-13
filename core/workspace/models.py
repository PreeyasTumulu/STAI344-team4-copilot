"""Pydantic data models for the Bicholia event planner workspace (COP-57)."""
from datetime import date, datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class EventStatus(str, Enum):
    INQUIRY = "inquiry"
    BOOKED = "booked"
    PLANNING = "planning"
    FINAL_WEEK = "final_week"
    CONFIRMED = "confirmed"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class VendorCategory(str, Enum):
    VENUE = "venue"
    CATERING = "catering"
    PHOTOGRAPHY = "photography"
    VIDEOGRAPHY = "videography"
    FLORIST = "florist"
    DECOR = "decor"
    MUSIC_DJ = "music_dj"
    HAIR_MAKEUP = "hair_makeup"
    INVITATIONS = "invitations"
    TRANSPORT = "transport"
    OTHER = "other"


class AssignmentStatus(str, Enum):
    INQUIRY = "inquiry"
    QUOTED = "quoted"
    BOOKED = "booked"
    CONTRACTED = "contracted"
    DEPOSIT_PAID = "deposit_paid"
    CONFIRMED = "confirmed"
    PAID_IN_FULL = "paid_in_full"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class Client(BaseModel):
    id: Optional[str] = None
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class Event(BaseModel):
    id: Optional[str] = None
    title: str
    event_type: str = "wedding"  # wedding, corporate, birthday, gala, etc.
    client_id: Optional[str] = None
    event_date: Optional[date] = None
    venue: Optional[str] = None
    outdoor: bool = False  # weather is fetched only for outdoor events (COP-76)
    guest_count: Optional[int] = None
    budget: Optional[float] = None
    status: EventStatus = EventStatus.PLANNING
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class Vendor(BaseModel):
    id: Optional[str] = None
    name: str
    category: VendorCategory = VendorCategory.OTHER
    contact_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    rating: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    notes: Optional[str] = None
    custom_fields: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None


class Assignment(BaseModel):
    id: Optional[str] = None
    event_id: str
    vendor_id: str
    role: Optional[str] = None
    quoted_amount: Optional[float] = None
    contracted_amount: Optional[float] = None
    status: AssignmentStatus = AssignmentStatus.INQUIRY
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class Task(BaseModel):
    id: Optional[str] = None
    event_id: str
    title: str
    due_date: Optional[date] = None
    owner: Optional[str] = None
    is_done: bool = False
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class Payment(BaseModel):
    id: Optional[str] = None
    assignment_id: str
    event_id: Optional[str] = None  # denormalized for fast queries
    amount: float
    due_date: Optional[date] = None
    paid_date: Optional[date] = None
    status: PaymentStatus = PaymentStatus.PENDING
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class Note(BaseModel):
    id: Optional[str] = None
    event_id: str
    content: str
    author: Optional[str] = None
    created_at: Optional[datetime] = None


class TimelineItem(BaseModel):
    """One entry in an event's run-of-show timeline with optional vendor call time (COP-78)."""
    id: Optional[str] = None
    event_id: str
    time: str  # HH:MM (24h) for chronological sorting
    title: str
    vendor_id: Optional[str] = None
    call_time: Optional[str] = None  # vendor arrival/setup time e.g. "12:30"
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class PersonRole(str, Enum):
    CLIENT = "client"
    GUEST = "guest"
    VENDOR_CONTACT = "vendor_contact"


class ConsentSource(str, Enum):
    FORM = "form"
    EMAIL = "email"
    VERBAL = "verbal"
    OTHER = "other"


class Person(BaseModel):
    """People & DPDP consent register entry (COP-100, s5/s6/s9)."""
    id: Optional[str] = None
    name: str
    role: PersonRole = PersonRole.GUEST
    event_id: Optional[str] = None
    vendor_id: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    purpose: Optional[str] = None
    notice_given_at: Optional[datetime] = None
    notice_version: Optional[str] = None
    consent_source: Optional[ConsentSource] = None
    consent_given_at: Optional[datetime] = None
    withdrawn_at: Optional[datetime] = None
    is_minor: bool = False
    guardian_id: Optional[str] = None
    guardian_name: Optional[str] = None
    guardian_contact: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None

    @property
    def is_withdrawn(self) -> bool:
        return self.withdrawn_at is not None
