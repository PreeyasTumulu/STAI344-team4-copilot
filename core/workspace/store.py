"""Workspace SQLite persistence store for Bicholia event planner workspace (COP-57)."""
import os
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, date
from typing import Iterator, List, Optional, Dict, Any

from core.workspace.models import (
    Client, Event, Vendor, Assignment, Task, Payment, Note, TimelineItem,
    Person, EventStatus, VendorCategory, AssignmentStatus, PaymentStatus,
    PersonRole, ConsentSource,
)

CURRENT_SCHEMA_VERSION = 3


class WorkspaceStore:
    """Embedded SQLite persistence store for the Bicholia event planner workspace.

    Stores clients, events, vendors, assignments, tasks, payments, notes, and timeline_items in data/bicholia.db.
    Zero network access, pure local storage with schema migrations table.
    """

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
            # BICHOLIA_DATA_DIR points tests (COP-73) at a temporary folder instead of data/
            data_dir = os.environ.get("BICHOLIA_DATA_DIR") or os.path.join(base_dir, "data")
            os.makedirs(data_dir, exist_ok=True)
            db_path = os.path.join(data_dir, "bicholia.db")
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _get_connection(self) -> Iterator[sqlite3.Connection]:
        """Opens a connection, enables foreign keys and row_factory, commits and closes."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted rows, or the file keeps their text (COP-110)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor = conn.execute("SELECT MAX(version) FROM schema_version")
            row = cursor.fetchone()
            current_version = row[0] if (row and row[0] is not None) else 0

            if current_version < 1:
                self._migrate_v1(conn)
                conn.execute("INSERT INTO schema_version (version) VALUES (1)")

            if current_version < 2:
                self._migrate_v2(conn)
                conn.execute("INSERT INTO schema_version (version) VALUES (2)")

            if current_version < 3:
                self._migrate_v3(conn)
                conn.execute("INSERT INTO schema_version (version) VALUES (3)")

            e_cols = [r["name"] for r in conn.execute("PRAGMA table_info(events)").fetchall()]
            if e_cols and "outdoor" not in e_cols:
                conn.execute("ALTER TABLE events ADD COLUMN outdoor INTEGER NOT NULL DEFAULT 0")

            # Column migration for vendors table
            v_cols = [r["name"] for r in conn.execute("PRAGMA table_info(vendors)").fetchall()]
            if v_cols and "custom_fields" not in v_cols:
                conn.execute("ALTER TABLE vendors ADD COLUMN custom_fields TEXT")

    def _migrate_v2(self, conn: sqlite3.Connection) -> None:
        """Create timeline_items table for event run-of-show (COP-78)."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS timeline_items (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                time TEXT NOT NULL,
                title TEXT NOT NULL,
                vendor_id TEXT,
                call_time TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
                FOREIGN KEY (vendor_id) REFERENCES vendors(id) ON DELETE SET NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_timeline_event_time ON timeline_items(event_id, time)")

    def _migrate_v3(self, conn: sqlite3.Connection) -> None:
        """Create people table for DPDP consent & minor/guardian register (COP-100)."""
        conn.execute("""
            CREATE TABLE IF NOT EXISTS people (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                event_id TEXT,
                vendor_id TEXT,
                email TEXT,
                phone TEXT,
                purpose TEXT,
                notice_given_at TIMESTAMP,
                notice_version TEXT,
                consent_source TEXT,
                consent_given_at TIMESTAMP,
                withdrawn_at TIMESTAMP,
                is_minor INTEGER NOT NULL DEFAULT 0,
                guardian_id TEXT,
                guardian_name TEXT,
                guardian_contact TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE SET NULL,
                FOREIGN KEY (vendor_id) REFERENCES vendors(id) ON DELETE SET NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_people_event ON people(event_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_people_role ON people(role)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_people_vendor ON people(vendor_id)")

    def _migrate_v1(self, conn: sqlite3.Connection) -> None:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT,
                phone TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                event_type TEXT NOT NULL,
                client_id TEXT,
                event_date DATE,
                venue TEXT,
                guest_count INTEGER,
                budget REAL,
                status TEXT NOT NULL,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE SET NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS vendors (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                contact_name TEXT,
                email TEXT,
                phone TEXT,
                rating REAL,
                notes TEXT,
                custom_fields TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS assignments (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                vendor_id TEXT NOT NULL,
                role TEXT,
                quoted_amount REAL,
                contracted_amount REAL,
                status TEXT NOT NULL,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
                FOREIGN KEY (vendor_id) REFERENCES vendors(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                title TEXT NOT NULL,
                due_date DATE,
                owner TEXT,
                is_done INTEGER NOT NULL DEFAULT 0,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id TEXT PRIMARY KEY,
                assignment_id TEXT NOT NULL,
                event_id TEXT,
                amount REAL NOT NULL,
                due_date DATE,
                paid_date DATE,
                status TEXT NOT NULL,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                content TEXT NOT NULL,
                author TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
            )
        """)

    # ---------------------------------------------------------------- clients
    def create_client(self, client: Client) -> Client:
        cid = client.id or f"cli_{uuid.uuid4().hex[:10]}"
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO clients (id, name, email, phone, notes) VALUES (?, ?, ?, ?, ?)",
                (cid, client.name, client.email, client.phone, client.notes),
            )
        return self.get_client(cid)  # type: ignore

    def get_client(self, client_id: str) -> Optional[Client]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
            if not row:
                return None
            return Client(**dict(row))

    def list_clients(self) -> List[Client]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM clients ORDER BY name ASC").fetchall()
            return [Client(**dict(r)) for r in rows]

    # ---------------------------------------------------------------- events
    def create_event(self, event: Event) -> Event:
        eid = event.id or f"evt_{uuid.uuid4().hex[:10]}"
        status_val = event.status.value if isinstance(event.status, EventStatus) else str(event.status)
        date_val = event.event_date.isoformat() if event.event_date else None
        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO events 
                   (id, title, event_type, client_id, event_date, venue, guest_count, budget, status, notes, outdoor)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (eid, event.title, event.event_type, event.client_id, date_val,
                 event.venue, event.guest_count, event.budget, status_val, event.notes, int(event.outdoor)),
            )
        return self.get_event(eid)  # type: ignore

    def get_event(self, event_id: str) -> Optional[Event]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            if d.get("event_date") and isinstance(d["event_date"], str):
                d["event_date"] = date.fromisoformat(d["event_date"])
            return Event(**d)

    def list_events(self, status: Optional[str] = None) -> List[Event]:
        with self._get_connection() as conn:
            if status:
                rows = conn.execute("SELECT * FROM events WHERE status = ? ORDER BY event_date ASC", (status,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM events ORDER BY event_date ASC").fetchall()
            res = []
            for r in rows:
                d = dict(r)
                if d.get("event_date") and isinstance(d["event_date"], str):
                    d["event_date"] = date.fromisoformat(d["event_date"])
                res.append(Event(**d))
            return res

    def update_event(self, event_id: str, updates: Dict[str, Any]) -> Optional[Event]:
        allowed = {"title", "event_type", "client_id", "event_date", "venue", "guest_count", "budget", "status", "notes", "outdoor"}
        fields = {k: v for k, v in updates.items() if k in allowed}
        if not fields:
            return self.get_event(event_id)
        if "status" in fields and isinstance(fields["status"], EventStatus):
            fields["status"] = fields["status"].value
        if "event_date" in fields and isinstance(fields["event_date"], date):
            fields["event_date"] = fields["event_date"].isoformat()

        clauses = [f"{k} = ?" for k in fields]
        params = list(fields.values()) + [event_id]
        with self._get_connection() as conn:
            conn.execute(f"UPDATE events SET {', '.join(clauses)} WHERE id = ?", params)
        return self.get_event(event_id)

    def erase_event(self, event_id: str) -> Dict[str, int]:
        """Delete an event and everything tied to it (COP-97, DPDP s8(7)): its tasks, assignments,
        payments, notes, timeline items and weather cache go with it (ON DELETE CASCADE), as do its
        clients and guests in the people register. Its client
        is deleted too if no other event uses them. Vendors stay: the directory is shared across
        events. Returns row counts per table. COP-101 builds per-person export and erase on this."""
        counts: Dict[str, int] = {}
        with self._get_connection() as conn:
            row = conn.execute("SELECT client_id FROM events WHERE id = ?", (event_id,)).fetchone()
            if row is None:
                return counts
            for table in ("tasks", "assignments", "payments", "notes", "timeline_items"):
                counts[table] = conn.execute(
                    f"SELECT COUNT(*) FROM {table} WHERE event_id = ?", (event_id,)).fetchone()[0]
            # The event's clients and guests go with it (COP-100). Vendor contacts stay with the shared
            # vendor directory; the foreign key only clears their event.
            counts["people"] = conn.execute("DELETE FROM people WHERE event_id = ? AND role != ?",
                                            (event_id, PersonRole.VENDOR_CONTACT.value)).rowcount
            conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            counts["events"] = 1
            client_id = row["client_id"]
            if client_id and not conn.execute(
                    "SELECT 1 FROM events WHERE client_id = ? LIMIT 1", (client_id,)).fetchone():
                counts["clients"] = conn.execute("DELETE FROM clients WHERE id = ?", (client_id,)).rowcount
        return counts

    # ---------------------------------------------------------------- vendors
    def _row_to_vendor(self, row: sqlite3.Row) -> Vendor:
        d = dict(row)
        if d.get("custom_fields") and isinstance(d["custom_fields"], str):
            try:
                d["custom_fields"] = json.loads(d["custom_fields"])
            except Exception:
                d["custom_fields"] = {}
        elif not d.get("custom_fields"):
            d["custom_fields"] = {}
        return Vendor(**d)

    def create_vendor(self, vendor: Vendor) -> Vendor:
        vid = vendor.id or f"ven_{uuid.uuid4().hex[:10]}"
        cat_val = vendor.category.value if isinstance(vendor.category, VendorCategory) else str(vendor.category)
        cf_val = json.dumps(vendor.custom_fields) if vendor.custom_fields else None
        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO vendors (id, name, category, contact_name, email, phone, rating, notes, custom_fields)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (vid, vendor.name, cat_val, vendor.contact_name, vendor.email, vendor.phone, vendor.rating, vendor.notes, cf_val),
            )
        return self.get_vendor(vid)  # type: ignore

    def get_vendor(self, vendor_id: str) -> Optional[Vendor]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM vendors WHERE id = ?", (vendor_id,)).fetchone()
            if not row:
                return None
            return self._row_to_vendor(row)

    def list_vendors(self, category: Optional[str] = None) -> List[Vendor]:
        with self._get_connection() as conn:
            if category:
                rows = conn.execute("SELECT * FROM vendors WHERE category = ? ORDER BY name ASC", (category,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM vendors ORDER BY name ASC").fetchall()
            return [self._row_to_vendor(r) for r in rows]

    def update_vendor(self, vendor_id: str, updates: Dict[str, Any]) -> Optional[Vendor]:
        allowed = {"name", "category", "contact_name", "email", "phone", "rating", "notes", "custom_fields"}
        fields = {k: v for k, v in updates.items() if k in allowed}
        if not fields:
            return self.get_vendor(vendor_id)
        if "category" in fields and isinstance(fields["category"], VendorCategory):
            fields["category"] = fields["category"].value
        if "custom_fields" in fields and isinstance(fields["custom_fields"], dict):
            fields["custom_fields"] = json.dumps(fields["custom_fields"])

        clauses = [f"{k} = ?" for k in fields]
        params = list(fields.values()) + [vendor_id]
        with self._get_connection() as conn:
            conn.execute(f"UPDATE vendors SET {', '.join(clauses)} WHERE id = ?", params)
        return self.get_vendor(vendor_id)

    # ---------------------------------------------------------------- assignments
    def create_assignment(self, assignment: Assignment) -> Assignment:
        aid = assignment.id or f"asg_{uuid.uuid4().hex[:10]}"
        st_val = assignment.status.value if isinstance(assignment.status, AssignmentStatus) else str(assignment.status)
        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO assignments
                   (id, event_id, vendor_id, role, quoted_amount, contracted_amount, status, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (aid, assignment.event_id, assignment.vendor_id, assignment.role,
                 assignment.quoted_amount, assignment.contracted_amount, st_val, assignment.notes),
            )
        return self.get_assignment(aid)  # type: ignore

    def get_assignment(self, assignment_id: str) -> Optional[Assignment]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM assignments WHERE id = ?", (assignment_id,)).fetchone()
            if not row:
                return None
            return Assignment(**dict(row))

    def list_assignments(self, event_id: Optional[str] = None, vendor_id: Optional[str] = None) -> List[Assignment]:
        with self._get_connection() as conn:
            if event_id and vendor_id:
                rows = conn.execute("SELECT * FROM assignments WHERE event_id = ? AND vendor_id = ?", (event_id, vendor_id)).fetchall()
            elif event_id:
                rows = conn.execute("SELECT * FROM assignments WHERE event_id = ?", (event_id,)).fetchall()
            elif vendor_id:
                rows = conn.execute("SELECT * FROM assignments WHERE vendor_id = ?", (vendor_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM assignments").fetchall()
            return [Assignment(**dict(r)) for r in rows]

    def update_assignment_status(self, assignment_id: str, status: AssignmentStatus) -> Optional[Assignment]:
        st_val = status.value if isinstance(status, AssignmentStatus) else str(status)
        with self._get_connection() as conn:
            conn.execute("UPDATE assignments SET status = ? WHERE id = ?", (st_val, assignment_id))
        return self.get_assignment(assignment_id)

    # ---------------------------------------------------------------- tasks
    def create_task(self, task: Task) -> Task:
        tid = task.id or f"tsk_{uuid.uuid4().hex[:10]}"
        date_val = task.due_date.isoformat() if task.due_date else None
        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO tasks (id, event_id, title, due_date, owner, is_done, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (tid, task.event_id, task.title, date_val, task.owner, 1 if task.is_done else 0, task.notes),
            )
        return self.get_task(tid)  # type: ignore

    def get_task(self, task_id: str) -> Optional[Task]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_done"] = bool(d["is_done"])
            if d.get("due_date") and isinstance(d["due_date"], str):
                d["due_date"] = date.fromisoformat(d["due_date"])
            return Task(**d)

    def list_tasks(self, event_id: Optional[str] = None, is_done: Optional[bool] = None) -> List[Task]:
        with self._get_connection() as conn:
            query = "SELECT * FROM tasks"
            clauses, params = [], []
            if event_id:
                clauses.append("event_id = ?")
                params.append(event_id)
            if is_done is not None:
                clauses.append("is_done = ?")
                params.append(1 if is_done else 0)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY due_date ASC"
            rows = conn.execute(query, params).fetchall()
            res = []
            for r in rows:
                d = dict(r)
                d["is_done"] = bool(d["is_done"])
                if d.get("due_date") and isinstance(d["due_date"], str):
                    d["due_date"] = date.fromisoformat(d["due_date"])
                res.append(Task(**d))
            return res

    def set_task_done(self, task_id: str, is_done: bool = True) -> Optional[Task]:
        with self._get_connection() as conn:
            conn.execute("UPDATE tasks SET is_done = ? WHERE id = ?", (1 if is_done else 0, task_id))
        return self.get_task(task_id)

    # ---------------------------------------------------------------- payments
    def create_payment(self, payment: Payment) -> Payment:
        pid = payment.id or f"pay_{uuid.uuid4().hex[:10]}"
        st_val = payment.status.value if isinstance(payment.status, PaymentStatus) else str(payment.status)
        due_val = payment.due_date.isoformat() if payment.due_date else None
        paid_val = payment.paid_date.isoformat() if payment.paid_date else None

        # resolve event_id from assignment if not provided
        event_id = payment.event_id
        if not event_id:
            asg = self.get_assignment(payment.assignment_id)
            if asg:
                event_id = asg.event_id

        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO payments
                   (id, assignment_id, event_id, amount, due_date, paid_date, status, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (pid, payment.assignment_id, event_id, payment.amount, due_val, paid_val, st_val, payment.notes),
            )
        return self.get_payment(pid)  # type: ignore

    def get_payment(self, payment_id: str) -> Optional[Payment]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            if d.get("due_date") and isinstance(d["due_date"], str):
                d["due_date"] = date.fromisoformat(d["due_date"])
            if d.get("paid_date") and isinstance(d["paid_date"], str):
                d["paid_date"] = date.fromisoformat(d["paid_date"])
            return Payment(**d)

    def list_payments(self, event_id: Optional[str] = None, status: Optional[str] = None) -> List[Payment]:
        with self._get_connection() as conn:
            query = "SELECT * FROM payments"
            clauses, params = [], []
            if event_id:
                clauses.append("event_id = ?")
                params.append(event_id)
            if status:
                clauses.append("status = ?")
                params.append(status)
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY due_date ASC"
            rows = conn.execute(query, params).fetchall()
            res = []
            for r in rows:
                d = dict(r)
                if d.get("due_date") and isinstance(d["due_date"], str):
                    d["due_date"] = date.fromisoformat(d["due_date"])
                if d.get("paid_date") and isinstance(d["paid_date"], str):
                    d["paid_date"] = date.fromisoformat(d["paid_date"])
                res.append(Payment(**d))
            return res

    def list_payments_due(self, days: int = 30) -> List[Payment]:
        """Lists pending or overdue payments due within the next N days."""
        with self._get_connection() as conn:
            rows = conn.execute(
                """SELECT * FROM payments 
                   WHERE status != 'paid' AND status != 'cancelled'
                     AND (due_date IS NULL OR due_date <= date('now', '+' || ? || ' days'))
                   ORDER BY due_date ASC""",
                (str(days),),
            ).fetchall()
            res = []
            for r in rows:
                d = dict(r)
                if d.get("due_date") and isinstance(d["due_date"], str):
                    d["due_date"] = date.fromisoformat(d["due_date"])
                if d.get("paid_date") and isinstance(d["paid_date"], str):
                    d["paid_date"] = date.fromisoformat(d["paid_date"])
                res.append(Payment(**d))
            return res

    def mark_payment_paid(
        self,
        payment_id: str,
        paid_on: Optional[date] = None,
        amount: Optional[float] = None,
    ) -> Optional[Payment]:
        """Mark an existing payment as paid on the given date (defaults to today) with optional amount override."""
        existing = self.get_payment(payment_id)
        if not existing:
            return None
        if existing.status == PaymentStatus.PAID:  # never overwrite the record of a payment
            when = f" on {existing.paid_date}" if existing.paid_date else ""
            raise ValueError(f"Payment '{payment_id}' is already paid{when}. Nothing was changed.")
        if amount is not None and amount <= 0:
            raise ValueError("Paid amount must be greater than zero.")
        if paid_on and paid_on > date.today():
            raise ValueError(f"The paid date {paid_on} is in the future. Nothing was changed.")
        paid_date_val = (paid_on or date.today()).isoformat()
        new_amount = float(amount) if amount is not None else existing.amount
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE payments SET status = ?, paid_date = ?, amount = ? WHERE id = ?",
                (PaymentStatus.PAID.value, paid_date_val, new_amount, payment_id),
            )
        return self.get_payment(payment_id)

    # ---------------------------------------------------------------- notes
    def create_note(self, note: Note) -> Note:
        nid = note.id or f"not_{uuid.uuid4().hex[:10]}"
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO notes (id, event_id, content, author) VALUES (?, ?, ?, ?)",
                (nid, note.event_id, note.content, note.author),
            )
        return self.get_note(nid)  # type: ignore

    def get_note(self, note_id: str) -> Optional[Note]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
            if not row:
                return None
            return Note(**dict(row))

    def list_notes(self, event_id: str) -> List[Note]:
        with self._get_connection() as conn:
            rows = conn.execute("SELECT * FROM notes WHERE event_id = ? ORDER BY created_at DESC", (event_id,)).fetchall()
            return [Note(**dict(r)) for r in rows]

    # ---------------------------------------------------------------- timeline_items (COP-78)
    def create_timeline_item(self, item: TimelineItem) -> TimelineItem:
        tid = item.id or f"tl_{uuid.uuid4().hex[:10]}"
        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO timeline_items (id, event_id, time, title, vendor_id, call_time, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (tid, item.event_id, item.time, item.title, item.vendor_id, item.call_time, item.notes),
            )
        return self.get_timeline_item(tid)  # type: ignore

    def get_timeline_item(self, item_id: str) -> Optional[TimelineItem]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM timeline_items WHERE id = ?", (item_id,)).fetchone()
            if not row:
                return None
            return TimelineItem(**dict(row))

    def list_timeline_items(self, event_id: str, vendor_id: Optional[str] = None) -> List[TimelineItem]:
        with self._get_connection() as conn:
            if vendor_id:
                rows = conn.execute(
                    "SELECT * FROM timeline_items WHERE event_id = ? AND vendor_id = ? ORDER BY time ASC",
                    (event_id, vendor_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM timeline_items WHERE event_id = ? ORDER BY time ASC",
                    (event_id,),
                ).fetchall()
            return [TimelineItem(**dict(r)) for r in rows]

    def update_timeline_item(self, item_id: str, updates: Dict[str, Any]) -> Optional[TimelineItem]:
        allowed = {"time", "title", "vendor_id", "call_time", "notes"}
        fields = {k: v for k, v in updates.items() if k in allowed}
        if not fields:
            return self.get_timeline_item(item_id)
        clauses = [f"{k} = ?" for k in fields]
        params = list(fields.values()) + [item_id]
        with self._get_connection() as conn:
            conn.execute(f"UPDATE timeline_items SET {', '.join(clauses)} WHERE id = ?", params)
        return self.get_timeline_item(item_id)

    def delete_timeline_item(self, item_id: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("DELETE FROM timeline_items WHERE id = ?", (item_id,))
            return cur.rowcount > 0

    def export_vendor_run_of_show(self, event_id: str, vendor_id: str) -> str:
        """Formats a vendor-specific run-of-show schedule with call times as copyable plain text."""
        evt = self.get_event(event_id)
        vendor = self.get_vendor(vendor_id)
        if not evt or not vendor:
            return "Event or vendor not found."
        items = self.list_timeline_items(event_id=event_id, vendor_id=vendor_id)
        call_times = sorted({it.call_time for it in items if it.call_time})
        lines = [
            f"RUN OF SHOW — {evt.title}",
            f"Vendor: {vendor.name}",
            f"Date: {evt.event_date or 'TBD'} | Venue: {evt.venue or 'TBD'}",
            f"Call Time(s): {', '.join(call_times) if call_times else 'See schedule below'}",
            "",
            "Schedule:",
        ]
        if not items:
            lines.append("- No timeline items assigned to this vendor yet.")
        else:
            for it in items:
                ct = f" (Vendor call time: {it.call_time})" if it.call_time else ""
                note = f" — {it.notes}" if it.notes else ""
                lines.append(f"- {it.time} | {it.title}{ct}{note}")
        return "\n".join(lines)

    # ---------------------------------------------------------------- people (COP-100)
    @staticmethod
    def _serialize_dt(val: Any) -> Optional[str]:
        if val is None:
            return None
        if isinstance(val, (datetime, date)):
            return val.isoformat()
        return str(val)

    @staticmethod
    def _row_to_person(row: sqlite3.Row) -> Person:
        d = dict(row)
        d["is_minor"] = bool(d.get("is_minor", 0))
        return Person(**d)

    def create_person(self, person: Person) -> Person:
        pid = person.id or f"per_{uuid.uuid4().hex[:10]}"
        role_val = person.role.value if isinstance(person.role, PersonRole) else str(person.role)
        source_val = (
            person.consent_source.value
            if isinstance(person.consent_source, ConsentSource)
            else person.consent_source
        )
        with self._get_connection() as conn:
            conn.execute(
                """INSERT INTO people (
                       id, name, role, event_id, vendor_id, email, phone, purpose,
                       notice_given_at, notice_version, consent_source, consent_given_at,
                       withdrawn_at, is_minor, guardian_id, guardian_name, guardian_contact, notes
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    pid, person.name, role_val, person.event_id, person.vendor_id,
                    person.email, person.phone, person.purpose,
                    self._serialize_dt(person.notice_given_at), person.notice_version,
                    source_val, self._serialize_dt(person.consent_given_at),
                    self._serialize_dt(person.withdrawn_at), int(person.is_minor),
                    person.guardian_id, person.guardian_name, person.guardian_contact,
                    person.notes,
                ),
            )
        return self.get_person(pid)  # type: ignore

    def get_person(self, person_id: str) -> Optional[Person]:
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()
            if not row:
                return None
            return self._row_to_person(row)

    def list_people(
        self,
        event_id: Optional[str] = None,
        role: Optional[str] = None,
        include_withdrawn: bool = True,
    ) -> List[Person]:
        clauses: List[str] = []
        params: List[Any] = []
        if event_id is not None:
            clauses.append("event_id = ?")
            params.append(event_id)
        if role is not None:
            role_val = role.value if isinstance(role, PersonRole) else str(role)
            clauses.append("role = ?")
            params.append(role_val)
        if not include_withdrawn:
            clauses.append("withdrawn_at IS NULL")
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._get_connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM people {where} ORDER BY name ASC",
                params,
            ).fetchall()
            return [self._row_to_person(r) for r in rows]

    def update_person(self, person_id: str, updates: Dict[str, Any]) -> Optional[Person]:
        allowed = {
            "name", "role", "event_id", "vendor_id", "email", "phone", "purpose",
            "notice_given_at", "notice_version", "consent_source", "consent_given_at",
            "withdrawn_at", "is_minor", "guardian_id", "guardian_name", "guardian_contact",
            "notes",
        }
        fields: Dict[str, Any] = {}
        for k, v in updates.items():
            if k not in allowed:
                continue
            if k == "role" and isinstance(v, PersonRole):
                v = v.value
            elif k == "consent_source" and isinstance(v, ConsentSource):
                v = v.value
            elif k in ("notice_given_at", "consent_given_at", "withdrawn_at"):
                v = self._serialize_dt(v)
            elif k == "is_minor":
                v = int(bool(v))
            fields[k] = v
        if not fields:
            return self.get_person(person_id)
        clauses = [f"{k} = ?" for k in fields]
        params = list(fields.values()) + [person_id]
        with self._get_connection() as conn:
            conn.execute(f"UPDATE people SET {', '.join(clauses)} WHERE id = ?", params)
        return self.get_person(person_id)

    def withdraw_consent(
        self,
        person_id: str,
        withdrawn_at: Optional[datetime] = None,
    ) -> Optional[Person]:
        """Record consent withdrawal timestamp for a person without deleting history."""
        from datetime import timezone
        ts = (withdrawn_at or datetime.now(timezone.utc)).isoformat()
        return self.update_person(person_id, {"withdrawn_at": ts})

    def delete_person(self, person_id: str) -> bool:
        with self._get_connection() as conn:
            cur = conn.execute("DELETE FROM people WHERE id = ?", (person_id,))
            return cur.rowcount > 0

