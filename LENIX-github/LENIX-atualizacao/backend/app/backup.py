"""Backup lógico portátil: JSON compactado, com verificação de integridade, restaurável em SQLite ou PostgreSQL."""
import base64, gzip, hashlib, json
from datetime import date, datetime
from sqlalchemy import Date, DateTime, LargeBinary, delete, insert, select, text
from . import config
from .db import Base, engine as dbe, now
from .models import Backup

SKIP = {"backups", "sessions"}


def dump(db, with_files=True) -> tuple[bytes, int]:
    out, n = {}, 0
    for t in Base.metadata.sorted_tables:
        if t.name in SKIP or (t.name == "files" and not with_files): continue
        rows = []
        for r in db.execute(select(t)).mappings():
            rows.append({k: {"_b": base64.b64encode(v).decode()} if isinstance(v, (bytes, memoryview)) else v.isoformat() if isinstance(v, (datetime, date)) else v for k, v in r.items()}); n += 1
        out[t.name] = rows
    body = json.dumps(out, ensure_ascii=False, sort_keys=True).encode()
    return gzip.compress(json.dumps({"lenix": config.VERSION, "criado": now().isoformat(), "arquivos": with_files, "sha256": hashlib.sha256(body).hexdigest()}).encode() + b"\n" + body, 6), n


def load(raw: bytes):
    try:
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as g: txt = g.read(1_500_000_000)
        head, body = txt.split(b"\n", 1); h = json.loads(head)
        if "lenix" not in h: raise ValueError
    except Exception: raise ValueError("O arquivo não é um backup da LENIX.")
    if hashlib.sha256(body).hexdigest() != h["sha256"]: raise ValueError("O backup está corrompido: a verificação de integridade falhou.")
    return h, json.loads(body)


def restore(raw: bytes) -> dict:
    """Tudo ou nada: se qualquer tabela falhar, o banco volta ao estado anterior."""
    h, data = load(raw); n = 0; tables = [t for t in Base.metadata.sorted_tables if t.name in data]
    with dbe.begin() as c:
        pg = c.dialect.name == "postgresql"
        if not pg: c.execute(text("PRAGMA defer_foreign_keys=ON"))
        c.execute(delete(Base.metadata.tables["sessions"]))
        wipe = [t for t in Base.metadata.sorted_tables if t.name in data]
        ft = Base.metadata.tables["files"]
        link = {} if h["arquivos"] else {i: cl for i, cl in c.execute(select(ft.c.id, ft.c.client_id)) if cl}    # arquivos atuais ficam; o vínculo com o cliente é refeito
        for t in reversed(wipe): c.execute(delete(t))
        for t in tables:
            rows = []
            for r in data[t.name]:
                d = {}
                for col in t.columns:
                    if col.name not in r: continue
                    v = r[col.name]
                    if v is not None:
                        if isinstance(col.type, LargeBinary): v = base64.b64decode(v["_b"])
                        elif isinstance(col.type, DateTime): v = datetime.fromisoformat(v)
                        elif isinstance(col.type, Date): v = date.fromisoformat(v)
                    d[col.name] = v
                rows.append(d)
            if t.name == "agents":      # chefia referencia a própria tabela
                boss = {r["id"]: r["boss_id"] for r in rows}; rows = [{**r, "boss_id": None} for r in rows]
            for i in range(0, len(rows), 200): c.execute(insert(t), rows[i:i + 200])
            if t.name == "agents":
                for k, v in boss.items():
                    if v: c.execute(t.update().where(t.c.id == k).values(boss_id=v))
            n += len(rows)
            if pg and "id" in t.c and t.c.id.autoincrement is not False: c.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}','id'), COALESCE((SELECT MAX(id) FROM {t.name}),0)+1, false)"))
        known = {r["id"] for r in data.get("clients", [])}
        for i, cl in link.items():
            if cl in known: c.execute(ft.update().where(ft.c.id == i).values(client_id=cl))
    return {"registros": n, "criado": h["criado"], "arquivos": h["arquivos"]}


def make(db, keep=5):
    """Cópia interna diária sem arquivos de mídia (cabem no banco gratuito). A cópia completa é baixada pelo proprietário."""
    raw, n = dump(db, with_files=False); b = Backup(size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), rows=n, data_blob=raw); db.add(b); db.flush()
    for (i,) in db.query(Backup.id).order_by(Backup.id.desc()).offset(keep).all(): db.query(Backup).filter_by(id=i).delete()
    return b
