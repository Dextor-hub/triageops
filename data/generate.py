"""Generate a synthetic, labelled set of IT service desk tickets plus a small KB.

Everything here is made up. The point is to get tickets that look like what an
L1 desk actually receives: short, sometimes rude, sometimes with typos, and
sometimes mentioning two problems at once.

Run:  python data/generate.py
Writes data/tickets.jsonl (all), data/train.jsonl (240), data/golden.jsonl (60)
and data/kb.json. Seeded, so the output is the same every run.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

SEED = 42
N_TICKETS = 300
N_GOLDEN = 60
HERE = Path(__file__).parent

# category -> (default assignment group, list of issue templates)
# each template: (text, kb_id, alternate group or None)
# The alternate group lets one category route to two teams, which is how real
# desks work (e.g. a VPN client crash goes to EUC, a VPN gateway outage to Network).
CATALOG = {
    "access": ("IAM Team", [
        ("my AD account is locked after too many wrong password tries", "KB-101", None),
        ("forgot my windows password, can you reset it", "KB-101", "Service Desk L1"),
        ("not getting the MFA code on my phone, changed my number last week", "KB-102", None),
        ("need access to the {share} shared drive for the new project", "KB-103", None),
        ("SAP login says user expired, cannot post invoices", "KB-104", None),
        ("new joiner {name} has no laptop login yet, joined today", "KB-105", None),
        ("password expired while on leave and now self service portal won't load", "KB-101", "Service Desk L1"),
        ("please remove access for {name}, last working day was friday", "KB-105", None),
        ("authenticator app shows wrong codes after phone reset", "KB-102", None),
        ("jira says I don't have permission to view the {share} board", "KB-103", None),
    ]),
    "network": ("Network Ops", [
        ("VPN keeps disconnecting every 10 minutes when working from home", "KB-201", None),
        ("wifi on {floor} floor is very slow since morning", "KB-202", None),
        ("cannot reach the intranet site, getting DNS error", "KB-203", None),
        ("GlobalProtect client crashes on launch after windows update", "KB-201", "End User Computing"),
        ("LAN port at my desk {desk} is dead, no link light", "KB-204", "Service Desk L1"),
        ("whole {floor} floor has no internet", "KB-202", None),
        ("site to site link to the {city} branch is down", "KB-205", None),
        ("guest wifi password not working for visitors in reception", "KB-202", "Service Desk L1"),
        ("internet very slow, pages take a minute to open", "KB-202", None),
        ("vpn connects but I can't open any internal apps", "KB-203", None),
    ]),
    "hardware": ("End User Computing", [
        ("laptop battery drains in under an hour", "KB-301", None),
        ("printer on {floor} floor is jammed again", "KB-302", "Service Desk L1"),
        ("second monitor not detected after docking", "KB-303", None),
        ("laptop screen flickering and has a line across it", "KB-301", None),
        ("keyboard keys not working, spilled tea on it", "KB-304", None),
        ("need a new mouse, the scroll wheel is broken", "KB-304", "Service Desk L1"),
        ("laptop won't power on at all, no lights", "KB-301", None),
        ("printer prints blank pages", "KB-302", None),
        ("docking station not charging the laptop", "KB-303", None),
        ("headset mic not picked up by laptop", "KB-304", None),
    ]),
    "software": ("Application Support", [
        ("excel crashes whenever I open the {report} report", "KB-401", None),
        ("need {app} installed on my laptop for the project", "KB-402", "End User Computing"),
        ("{app} license expired, says please activate", "KB-403", None),
        ("the {app} app is very slow to load data", "KB-401", None),
        ("getting error 500 on the expense portal when submitting claim", "KB-404", None),
        ("windows update stuck at 35 percent for an hour", "KB-405", "End User Computing"),
        ("{app} shows runtime error and closes", "KB-401", None),
        ("HR portal leave balance not updating", "KB-404", None),
        ("please install python and vs code, I don't have admin rights", "KB-402", "End User Computing"),
        ("timesheet tool not saving entries for this week", "KB-404", None),
    ]),
    "email": ("Messaging Team", [
        ("outlook not syncing, inbox stuck since yesterday", "KB-501", None),
        ("mailbox full, cannot send any mail", "KB-502", None),
        ("teams meeting audio not working, others can't hear me", "KB-503", "End User Computing"),
        ("need a shared mailbox for the {share} team", "KB-504", None),
        ("emails to {city} client bouncing back with 550 error", "KB-505", None),
        ("outlook keeps asking for password again and again", "KB-501", None),
        ("calendar invites not showing in teams", "KB-503", None),
        ("add me to the {share} distribution list", "KB-504", "Service Desk L1"),
        ("teams status always shows offline", "KB-503", None),
        ("outlook search returns no results", "KB-501", None),
    ]),
    "security": ("Security Ops", [
        ("got a suspicious email asking me to verify my bank details, clicked the link", "KB-601", None),
        ("antivirus popup says threat found on my laptop", "KB-602", None),
        ("I think someone else logged into my account, saw unknown login alert", "KB-603", None),
        ("lost my company laptop in a cab", "KB-604", None),
        ("USB drive blocked, need to copy client files", "KB-605", None),
        ("phishing mail pretending to be the CEO asking for gift cards", "KB-601", None),
        ("files on shared drive renamed with strange extension", "KB-602", None),
        ("received an OTP I didn't request", "KB-603", "IAM Team"),
        ("my phone with company email got stolen", "KB-604", None),
        ("website blocked by proxy but I need it for work", "KB-605", "Network Ops"),
    ]),
}

FILL = {
    "share": ["Finance", "Marketing", "Project Atlas", "HR", "Sales-West", "Payroll"],
    "name": ["Ravi Kumar", "Priya S", "Ankit", "Meera Nair", "Suresh", "Divya R"],
    "floor": ["3rd", "4th", "5th", "7th", "ground"],
    "desk": ["4B-12", "3A-07", "5C-22", "7D-01"],
    "city": ["Pune", "Chennai", "Hyderabad", "Noida", "Bengaluru"],
    "report": ["monthly sales", "GST", "inventory", "payroll"],
    "app": ["Tableau", "Power BI", "AutoCAD", "SQL Developer", "Zoom", "Acrobat Pro"],
}

OPENERS = ["", "", "", "Hi team, ", "Hello, ", "urgent: ", "Hi, ", "Dear IT, ", "pls help - ", "good morning, "]
CLOSERS = ["", "", "", " thanks", " please help asap", " Regards", " - sent from mobile", " this is blocking my work",
           " tried restarting already", " same issue as last week"]

# Impact cues push priority up or down. Priority is derived from these, plus a
# little randomness, which is roughly how a human dispatcher sets it too.
HIGH_IMPACT = ["whole team is affected", "client demo in 30 mins", "production is down", "entire floor affected",
               "CFO is waiting on this", "month end closing today"]
LOW_IMPACT = ["no rush", "whenever you get time", "not urgent", "can wait till next week"]

# Text that mixes two areas. Label follows the first (main) problem, but the
# second phrase adds words from another category on purpose.
CROSS_NOISE = {
    "access": " also outlook is slow",
    "network": " and my password expires soon",
    "hardware": " teams also keeps crashing",
    "software": " the wifi is a bit slow too",
    "email": " laptop fan is loud as well",
    "security": " also need excel reinstalled",
}


# Real desks get tickets that say almost nothing. The label on these is whatever
# the dispatcher eventually found, so the text alone cannot predict it well.
# These should come out with low confidence and get escalated.
VAGUE = [
    "system not working since morning, please call me",
    "nothing is working, need help urgently",
    "error coming again, screenshot attached",
    "please check my machine, very slow and giving issues",
    "cannot login to anything",
    "same problem as my last ticket, still not fixed",
    "getting some popup when I open laptop",
    "work is stuck, please call on extension 4412",
]

# Synonyms so the same issue does not always use the same words.
SYNONYMS = {
    "laptop": ["laptop", "laptop", "system", "machine", "notebook"],
    "outlook": ["outlook", "outlook", "mail client", "MS outlook"],
    "password": ["password", "password", "pwd", "passwd"],
    "wifi": ["wifi", "wifi", "wi-fi", "wireless"],
    "slow": ["slow", "slow", "sluggish", "very laggy"],
    "cannot": ["cannot", "can't", "unable to", "not able to"],
    "not working": ["not working", "not working", "dead", "broken"],
    "crashes": ["crashes", "crashes", "hangs and closes", "freezes"],
}


def vary(text: str, rng: random.Random) -> str:
    for word, options in SYNONYMS.items():
        if word in text:
            text = text.replace(word, rng.choice(options), 1)
    return text


def typo(text: str, rng: random.Random) -> str:
    """Swap two adjacent letters in one or two words, like a fast typist."""
    words = text.split()
    for _ in range(rng.choice([1, 2])):
        i = rng.randrange(len(words))
        w = words[i]
        if len(w) > 3:
            j = rng.randrange(len(w) - 1)
            words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def fill(template: str, rng: random.Random) -> str:
    out = template
    for key, values in FILL.items():
        out = out.replace("{" + key + "}", rng.choice(values))
    return out


def make_priority(category: str, impact: str | None, rng: random.Random) -> str:
    base = {"security": 2, "network": 2, "access": 3, "email": 3, "software": 3, "hardware": 3}[category]
    if impact == "high":
        base -= 1
    elif impact == "low":
        base += 1
    # a dispatcher is not perfectly consistent
    r = rng.random()
    if r < 0.08:
        base -= 1
    elif r > 0.92:
        base += 1
    return f"P{min(max(base, 1), 4)}"


def generate(seed: int = SEED, n: int = N_TICKETS) -> list[dict]:
    rng = random.Random(seed)
    cats = list(CATALOG)
    tickets = []
    for i in range(n):
        cat = cats[i % len(cats)]
        default_group, templates = CATALOG[cat]
        text, kb_id, alt_group = rng.choice(templates)
        vague = rng.random() < 0.07
        if vague:
            text = rng.choice(VAGUE)
        body = vary(fill(text, rng), rng)

        impact = None
        r = rng.random()
        if r < 0.2:
            impact = "high"
            body += ", " + rng.choice(HIGH_IMPACT)
        elif r < 0.32:
            impact = "low"
            body += ", " + rng.choice(LOW_IMPACT)

        ambiguous = rng.random() < 0.12
        if ambiguous:
            body += CROSS_NOISE[cat]
        if rng.random() < 0.25:
            body = typo(body, rng)
        if rng.random() < 0.3:
            body = body.lower()

        body = (rng.choice(OPENERS) + body + rng.choice(CLOSERS)).strip()
        # alt group applies to its template most of the time, not always
        group = alt_group if (alt_group and rng.random() < 0.8) else default_group
        priority = make_priority(cat, impact, rng)

        # a small share of labels are just wrong, like in any real ticket export
        label_noise = rng.random() < 0.04
        if label_noise:
            group = rng.choice([g for g in ALL_GROUPS if g != group])

        tickets.append({
            "id": f"T{i + 1:04d}",
            "text": body,
            "category": cat,
            "priority": priority,
            "group": group,
            "kb_id": kb_id,
            "ambiguous": ambiguous,
            "vague": vague,
            "label_noise": label_noise,
        })
    rng.shuffle(tickets)
    return tickets


ALL_GROUPS = sorted({g for g, _ in CATALOG.values()} | {"Service Desk L1"})

KB = [
    {"id": "KB-101", "category": "access", "title": "Unlock account or reset AD password",
     "fix": "Use the self service portal (sspr.company.local) to unlock or reset. If it fails, L1 verifies identity on a call and resets from AD Users and Computers. Sign out of all devices afterwards so old cached passwords stop locking the account."},
    {"id": "KB-102", "category": "access", "title": "MFA codes not arriving or wrong",
     "fix": "Check phone time is set to automatic. Re-register the authenticator from the MFA setup page. If the phone number changed, IAM must update it after a manager approval in the access tool."},
    {"id": "KB-103", "category": "access", "title": "Request access to shared drive, board or folder",
     "fix": "Raise an access request in the catalog naming the resource. The resource owner approves, then IAM adds the user to the matching AD group. Access shows after the next login."},
    {"id": "KB-104", "category": "access", "title": "SAP user expired or locked",
     "fix": "IAM extends validity in SU01 after the manager confirms. User should log off and log back in after 15 minutes."},
    {"id": "KB-105", "category": "access", "title": "Joiner and leaver account changes",
     "fix": "HR ticket must exist first. IAM creates or disables the account on the effective date and removes group memberships for leavers."},
    {"id": "KB-201", "category": "network", "title": "VPN drops or client will not start",
     "fix": "Update to the latest VPN client, switch to the nearest gateway, and disable power saving on the Wi-Fi adapter. If the client crashes after a Windows update, reinstall it from Software Center."},
    {"id": "KB-202", "category": "network", "title": "Slow or no Wi-Fi / internet in office",
     "fix": "Check if others nearby are affected. If a whole floor is down, Network Ops checks the access point and switch uplink. For one user, forget and rejoin the corporate SSID."},
    {"id": "KB-203", "category": "network", "title": "Internal sites not resolving (DNS)",
     "fix": "Run ipconfig /flushdns, reconnect VPN, confirm DNS servers are the corporate ones. Escalate to Network Ops if several users see it."},
    {"id": "KB-204", "category": "network", "title": "Dead LAN port at desk",
     "fix": "Try another cable and port. Log the desk number so the port can be patched in the comms room."},
    {"id": "KB-205", "category": "network", "title": "Branch link down",
     "fix": "Network Ops checks the ISP circuit and fails over to the backup link. Raise a P1/P2 with the carrier if down more than 15 minutes."},
    {"id": "KB-301", "category": "hardware", "title": "Laptop power, battery or display fault",
     "fix": "Hard reset (hold power 30 seconds), run the vendor diagnostics, then book a swap with EUC if it fails. Back up data first."},
    {"id": "KB-302", "category": "hardware", "title": "Printer jam or blank prints",
     "fix": "Clear the jam using the printer panel guide, check toner levels, and print a test page. Log a vendor call if the fault repeats."},
    {"id": "KB-303", "category": "hardware", "title": "Docking station and external monitor issues",
     "fix": "Update dock firmware and display driver, reseat the USB-C cable, and use Win+P to pick Extend."},
    {"id": "KB-304", "category": "hardware", "title": "Peripheral replacement (keyboard, mouse, headset)",
     "fix": "Collect a spare from the IT store on the ground floor against the ticket number. Liquid damage needs an EUC inspection."},
    {"id": "KB-401", "category": "software", "title": "Application crashes or is slow",
     "fix": "Clear the app cache, repair the install from Software Center, and check for pending updates. Share the error screenshot and time with Application Support."},
    {"id": "KB-402", "category": "software", "title": "Install software",
     "fix": "Approved software installs from Software Center without admin rights. Anything not listed needs a catalog request with manager approval."},
    {"id": "KB-403", "category": "software", "title": "License expired",
     "fix": "Application Support reassigns a license from the pool. Restart the app and sign in again."},
    {"id": "KB-404", "category": "software", "title": "Internal portal errors (expense, HR, timesheet)",
     "fix": "Clear browser cache and retry in a private window. If it still fails, Application Support checks server logs using the time of the error."},
    {"id": "KB-405", "category": "software", "title": "Windows update stuck",
     "fix": "Leave it for 30 minutes, then restart. If it loops, EUC runs the update troubleshooter or reimages."},
    {"id": "KB-501", "category": "email", "title": "Outlook not syncing, password prompts, search broken",
     "fix": "Restart Outlook, check the connection status, then rebuild the profile. For repeated password prompts clear Windows Credential Manager entries for Office."},
    {"id": "KB-502", "category": "email", "title": "Mailbox full",
     "fix": "Archive old mail and empty Deleted Items. Messaging can enable the online archive if the user qualifies."},
    {"id": "KB-503", "category": "email", "title": "Teams audio, presence or calendar problems",
     "fix": "Check device settings in Teams, clear the Teams cache folder, and sign out and in. Calendar sync issues need an Exchange check by Messaging."},
    {"id": "KB-504", "category": "email", "title": "Shared mailbox or distribution list request",
     "fix": "Raise a catalog request with the owner name. Messaging creates it and grants access within one working day."},
    {"id": "KB-505", "category": "email", "title": "Emails bouncing (NDR 550)",
     "fix": "Check the recipient address and whether the domain is blocked. Messaging reviews the message trace."},
    {"id": "KB-601", "category": "security", "title": "Phishing email received or link clicked",
     "fix": "Do not reply. Use the Report Phish button. If a link was clicked or details entered, change your password now and Security Ops will isolate the device."},
    {"id": "KB-602", "category": "security", "title": "Malware alert or strange file changes",
     "fix": "Disconnect from network immediately and do not shut down. Security Ops will take over the machine remotely."},
    {"id": "KB-603", "category": "security", "title": "Suspicious login or unexpected OTP",
     "fix": "Reset password and revoke sessions. Security Ops reviews sign-in logs for the account."},
    {"id": "KB-604", "category": "security", "title": "Lost or stolen device",
     "fix": "Report immediately. Security Ops triggers remote wipe and the user files a police report for asset records."},
    {"id": "KB-605", "category": "security", "title": "Blocked USB or website exception",
     "fix": "Raise an exception request with business justification. Security Ops approves time-bound access."},
]


def main() -> None:
    tickets = generate()
    golden = tickets[:N_GOLDEN]
    train = tickets[N_GOLDEN:]
    for name, rows in [("tickets", tickets), ("train", train), ("golden", golden)]:
        with open(HERE / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")
    with open(HERE / "kb.json", "w", encoding="utf-8") as f:
        json.dump(KB, f, indent=2)
    print(f"wrote {len(train)} train, {len(golden)} golden, {len(KB)} KB articles")


if __name__ == "__main__":
    main()
