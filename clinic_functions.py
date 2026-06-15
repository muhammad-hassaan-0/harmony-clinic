import re

PATIENTS_DB = {"patients": {}, "next_id": 1}
APPOINTMENTS_DB = {"appointments": {}, "next_id": 1}

_seed = [
    {"name": "John Smith", "phone": "555-111-2222", "dob": "1985-03-15"},
    {"name": "Jane Doe", "phone": "555-333-4444", "dob": "1992-07-22"},
]
for p in _seed:
    pid = PATIENTS_DB["next_id"]
    PATIENTS_DB["next_id"] += 1
    PATIENTS_DB["patients"][pid] = {**p, "id": pid}

APPOINTMENTS_DB["appointments"][1] = {
    "id": 1, "patient_id": 1, "patient_name": "John Smith",
    "patient_phone": "555-111-2222", "date": "2026-06-20",
    "time": "10:00 AM", "reason": "Annual physical", "status": "confirmed"
}
APPOINTMENTS_DB["next_id"] = 2
APPOINTMENTS_DB["appointments"][2] = {
    "id": 2, "patient_id": 2, "patient_name": "Jane Doe",
    "patient_phone": "555-333-4444", "date": "2026-06-22",
    "time": "02:00 PM", "reason": "Follow-up", "status": "confirmed"
}
APPOINTMENTS_DB["next_id"] = 3

AVAILABLE_SLOTS = [
    "09:00 AM", "09:30 AM", "10:00 AM", "10:30 AM",
    "11:00 AM", "11:30 AM", "01:00 PM", "01:30 PM",
    "02:00 PM", "02:30 PM", "03:00 PM", "03:30 PM",
    "04:00 PM", "04:30 PM"
]


def _normalize_phone(phone):
    digits = re.sub(r'\D', '', phone)
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"


def _get_patient_by_phone(phone):
    norm = _normalize_phone(phone)
    for pid, p in PATIENTS_DB["patients"].items():
        if _normalize_phone(p["phone"]) == norm:
            return pid, p
    return None, None


def get_clinic_info():
    return {
        "name": "Harmony Medical Clinic",
        "address": "123 Health Avenue, Suite 200, Springfield, IL 62701",
        "phone": "(555) 123-4567",
        "hours": "Mon–Fri 8AM–6PM, Sat 9AM–1PM, Sun closed",
        "services": ["Primary Care", "Pediatrics", "Cardiology", "Internal Medicine"],
        "doctors": [
            {"name": "Dr. Sarah Chen", "specialty": "Family Medicine"},
            {"name": "Dr. Michael Roberts", "specialty": "Internal Medicine"},
            {"name": "Dr. Emily Patel", "specialty": "Pediatrics"},
            {"name": "Dr. James Wilson", "specialty": "Cardiology"},
        ]
    }


def get_available_slots(date):
    return {"date": date, "available_slots": AVAILABLE_SLOTS}


def register_patient(name, phone, date_of_birth):
    norm_phone = _normalize_phone(phone)
    _, existing = _get_patient_by_phone(norm_phone)
    if existing:
        return {"error": f"Phone {norm_phone} already registered to {existing['name']}."}
    pid = PATIENTS_DB["next_id"]
    PATIENTS_DB["next_id"] += 1
    PATIENTS_DB["patients"][pid] = {"id": pid, "name": name, "phone": norm_phone, "dob": date_of_birth}
    return {"patient_id": pid, "message": f"Patient {name} registered.", "name": name, "phone": norm_phone}


def schedule_appointment(patient_name, patient_phone, date, time, reason):
    _, patient = _get_patient_by_phone(patient_phone)
    if not patient:
        return {"error": "Patient not found. Please register first."}
    appt_id = APPOINTMENTS_DB["next_id"]
    APPOINTMENTS_DB["next_id"] += 1
    APPOINTMENTS_DB["appointments"][appt_id] = {
        "id": appt_id, "patient_id": patient["id"], "patient_name": patient["name"],
        "patient_phone": patient["phone"], "date": date, "time": time,
        "reason": reason, "status": "confirmed"
    }
    return {"appointment_id": appt_id, "message": f"Confirmed for {patient['name']} on {date} at {time}."}


def cancel_appointment(appointment_id):
    appt_id = int(appointment_id)
    appt = APPOINTMENTS_DB["appointments"].get(appt_id)
    if not appt:
        return {"error": f"Appointment {appointment_id} not found."}
    appt["status"] = "cancelled"
    return {"message": f"Appointment {appointment_id} ({appt['date']} at {appt['time']}) cancelled."}


FUNCTION_MAP = {
    'get_clinic_info': get_clinic_info,
    'get_available_slots': get_available_slots,
    'register_patient': register_patient,
    'schedule_appointment': schedule_appointment,
    'cancel_appointment': cancel_appointment,
}
