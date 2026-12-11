"""Demo users for the hackathon. All names and UPI IDs are fictional."""

DEMO_USERS = [
    # user_id, role, name, language, upi_id
    ("J001", "jeweller", "Sri Ganesh Jewellers (demo)", "kn", None),
    ("J002", "jeweller", "Meenakshi Gold House (demo)", "ta", None),
    ("K001", "karigar", "Ravi K (demo karigar)", "kn", "ravi.demo@upi"),
    ("K002", "karigar", "Arup D (demo karigar)", "bn", "arup.demo@upi"),
]


def seed_demo_users(ledger) -> None:
    for uid, role, name, lang, upi in DEMO_USERS:
        exists = ledger.db.execute("SELECT 1 FROM users WHERE user_id=?", (uid,)).fetchone()
        if not exists:
            ledger.upsert_user(uid, role, name, lang, upi)
