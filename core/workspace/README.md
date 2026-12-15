# Bicholia Workspace Store Schema (`bicholia.db`)

Local SQLite persistence implemented in `core/workspace/store.py` (`WorkspaceStore`) with typed Pydantic models in `core/workspace/models.py`.

`PRAGMA foreign_keys = ON` and `PRAGMA secure_delete = ON` are enabled on every connection.

## Schema Version History
- **v1**: `clients`, `events`, `vendors`, `assignments`, `tasks`, `payments`, `notes` (plus additive columns `events.outdoor` and `vendors.custom_fields`).
- **v2**: `timeline_items` (COP-78 run-of-show & vendor call times).
- **v3**: `people` (COP-100 DPDP people & consent register).

## `people` Table (COP-100)

Stores consent, privacy-notice acknowledgement, withdrawal state, and minor/guardian linkage for data principals across three roles: `client`, `guest`, and `vendor_contact`.

| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `TEXT PRIMARY KEY` | Prefix `per_<hex>` |
| `name` | `TEXT NOT NULL` | Full name (`Person.name`) |
| `role` | `TEXT NOT NULL` | `client \| guest \| vendor_contact` (`PersonRole`) |
| `event_id` | `TEXT` | FK -> `events(id) ON DELETE SET NULL` |
| `vendor_id` | `TEXT` | FK -> `vendors(id) ON DELETE SET NULL` (set for `vendor_contact`) |
| `email` | `TEXT` | Contact email (redacted in read tools when `withdrawn_at` is set) |
| `phone` | `TEXT` | Contact phone (redacted in read tools when `withdrawn_at` is set) |
| `purpose` | `TEXT` | Declared processing purpose |
| `notice_given_at` | `TIMESTAMP` | When DPDP notice was presented |
| `notice_version` | `TEXT` | Notice version acknowledged (see `core/privacy/notice.py`) |
| `consent_source` | `TEXT` | `form \| email \| verbal \| other` (`ConsentSource`) |
| `consent_given_at` | `TIMESTAMP` | Timestamp consent was recorded |
| `withdrawn_at` | `TIMESTAMP` | Non-null once consent is withdrawn (`person.is_withdrawn == True`) |
| `is_minor` | `INTEGER NOT NULL DEFAULT 0` | Boolean flag for minor data principals |
| `guardian_id` | `TEXT` | Optional `people.id` of verifying adult/guardian |
| `guardian_name` | `TEXT` | Guardian display name |
| `guardian_contact` | `TEXT` | Guardian email/phone (redacted when `withdrawn_at` is set) |
| `notes` | `TEXT` | Internal notes |
| `created_at` | `TIMESTAMP` | Row creation timestamp |

### Store Methods (`WorkspaceStore`)
- `create_person(person: Person) -> Person`
- `get_person(person_id: str) -> Optional[Person]`
- `list_people(event_id: Optional[str] = None, role: Optional[str] = None, include_withdrawn: bool = True) -> List[Person]`
- `update_person(person_id: str, updates: Dict[str, Any]) -> Optional[Person]`
- `withdraw_consent(person_id: str, withdrawn_at: Optional[datetime] = None) -> Optional[Person]`
- `delete_person(person_id: str) -> bool`

### Tool Behavior
- `list_people` and `get_person` (`ToolRisk.READ_ONLY`) automatically redact `email`, `phone`, `guardian_contact`, and `notes` whenever `withdrawn_at` is populated.
