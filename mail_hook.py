import imaplib, smtplib, email, sqlite3, time, re, random, requests, os
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr

TEST = os.getenv("TEST_MODE") == "1"

IMAP_HOST = "imap.example.com"
SMTP_HOST = "smtp.example.com"
USER = "narcyz@example.com"
PASSWORD = "haslo"
API = "http://localhost:8000"
ALLOWED = {"ania@uni.pl", "piotr@uni.pl"}
FOOTER = "\n\n--\nTo jest symulacja AI na potrzeby badania."

db = sqlite3.connect("mail.db")
db.executescript("""
create table if not exists seen(msgid text primary key);
create table if not exists sessions(thread text primary key, session_id text);
create table if not exists log(thread text, role text, text text, ts real);
create table if not exists outbox(to_addr text, subject text, text text, parent text, refs text, send_at real);
""")

def body(msg):
    for part in msg.walk():
        if part.get_content_type() == "text/plain":
            return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
    return ""

def strip_quote(text):
    lines = []
    for line in text.splitlines():
        if line.startswith(">") or re.match(r"^(On|W dniu) .*(wrote|napisał)", line):
            break
        lines.append(line)
    return "\n".join(lines).strip()

def thread_key(msg, sender):
    refs = msg.get("References", "").split()
    root = refs[0] if refs else msg.get("In-Reply-To") or msg["Message-ID"]
    return sender + "|" + root

def get_session(thread):
    row = db.execute("select session_id from sessions where thread=?", (thread,)).fetchone()
    if row:
        return row[0]
    r = requests.post(API + "/sessions", timeout=30)
    r.raise_for_status()
    sid = r.json()["session_id"]
    db.execute("insert into sessions values(?,?)", (thread, sid))
    db.commit()
    return sid

def imap_conn():
    if TEST:
        return imaplib.IMAP4("localhost", 3143)
    return imaplib.IMAP4_SSL(IMAP_HOST)

def smtp_conn():
    if TEST:
        return smtplib.SMTP("localhost", 3025)
    return smtplib.SMTP_SSL(SMTP_HOST)

def pick_delay():
    r = random.random()
    if r < 0.6:
        return random.uniform(30, 600)
    if r < 0.9:
        return random.uniform(3600, 14400)
    return random.uniform(28800, 86400)

def handle(msg):
    msgid = msg["Message-ID"]
    if not msgid or db.execute("select 1 from seen where msgid=?", (msgid,)).fetchone():
        return
    sender = parseaddr(msg["From"])[1].lower()
    if sender not in ALLOWED or "noreply" in sender or msg.get("Auto-Submitted", "no") != "no":
        return
    text = strip_quote(body(msg))
    if not text:
        return
    thread = thread_key(msg, sender)
    sid = get_session(thread)
    real = pick_delay()
    delay = random.uniform(3, 8) if TEST else real
    r = requests.post(f"{API}/sessions/{sid}/messages",
                      json={"text": text, "delay_minutes": int(real / 60)}, timeout=60)
    r.raise_for_status()
    reply = r.json()["reply"]
    now = time.time()
    refs = (msg.get("References", "") + " " + msgid).strip()
    db.execute("insert into outbox values(?,?,?,?,?,?)",
               (sender, msg["Subject"] or "", reply + FOOTER, msgid, refs, now + delay))
    db.execute("insert into log values(?,?,?,?)", (thread, "user", text, now))
    db.execute("insert into log values(?,?,?,?)", (thread, "agent", reply, now + delay))
    db.execute("insert into seen values(?)", (msgid,))
    db.commit()

def send(to, subject, text, parent, refs):
    out = EmailMessage()
    out["From"] = USER
    out["To"] = to
    out["Subject"] = subject if subject.lower().startswith("re:") else "Re: " + subject
    out["Message-ID"] = make_msgid()
    out["In-Reply-To"] = parent
    out["References"] = refs
    out.set_content(text)
    with smtp_conn() as s:
        if not TEST:
            s.login(USER, PASSWORD)
        s.send_message(out)

def flush():
    rows = db.execute("select rowid, to_addr, subject, text, parent, refs from outbox where send_at <= ?",
                      (time.time(),)).fetchall()
    for rid, to, subject, text, parent, refs in rows:
        try:
            send(to, subject, text, parent, refs)
            db.execute("delete from outbox where rowid=?", (rid,))
            db.commit()
        except Exception as e:
            print("send error:", e)

def poll():
    imap = imap_conn()
    imap.login(USER, PASSWORD)
    imap.select("INBOX")
    _, data = imap.search(None, "UNSEEN")
    for num in data[0].split():
        try:
            _, raw = imap.fetch(num, "(BODY.PEEK[])")
            handle(email.message_from_bytes(raw[0][1]))
            imap.store(num, "+FLAGS", "\\Seen")
        except Exception as e:
            print("handle error:", e)
    imap.logout()

while True:
    try:
        poll()
    except Exception as e:
        print("poll error:", e)
    flush()
    time.sleep(10)
