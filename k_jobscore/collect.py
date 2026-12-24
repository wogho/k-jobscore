"""수집 한 회차: 목록 모으기 → 조건 거르기 → 저장 → 상세 확인(본문 + 이미지 글자, 경력·학력 판정)."""
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from . import live, ocr, opencall, score, store, verify
from .config import SITE_KO
from . import filters
from .filters import categorize, passes
from .http import Net, SiteDown
from .sources import SOURCES, Ctx
from .sources.company import SITE as COMPANY, conditions as site_conditions


def reclassify(c, cfg):
    """직무 설정이 바뀌면 저장된 공고를 다시 분류 — 맞는 직무가 없으면 지운다 → (남김, 지움)."""
    keep = drop = 0
    filters.LEARNED = store.load_types(c)
    for source, sid, title, company in c.execute("select source, sid, title, company from postings").fetchall():
        cats = categorize(title, company, cfg["roles"])
        d = c.execute("select coalesce(body,''), coalesce(ocr,''), error from details where source=? and sid=?", (source, sid)).fetchone()
        if not cats and opencall.is_open(title, company, cfg):
            cats = opencall.resolve(title, company, d[0] + "\n" + d[1], cfg) if d and not d[2] else [opencall.OPEN]
        elif cats and d and not d[2] and opencall.office_duty(d[0] + "\n" + d[1]):
            cats = [opencall.EXCLUDED]   # 제목은 IT 직무 표현이지만 본문 업무가 사무·경영지원뿐(12-20)
        if cats:
            c.execute("update postings set cats=? where source=? and sid=?", (",".join(cats), source, sid))
            keep += 1
        else:
            c.execute("delete from postings where source=? and sid=?", (source, sid))
            drop += 1
    c.commit()
    return keep, drop


def collect(c, cfg, only=None, log=print):
    now = datetime.now().isoformat(timespec="seconds")
    net = Net(cfg)
    seen = set(c.execute("select source, sid from postings").fetchall()) | set(c.execute("select source, sid from seen").fetchall())
    ctx = Ctx(cfg, net, seen)
    summary = []
    for name, mod in SOURCES.items():
        if not cfg["sources"].get(name) or (only and only != name):
            continue
        try:
            rows, ids, errs = [], set(), []
            for q in mod.queries(cfg):
                try:
                    got = mod.search(ctx, q, cfg["pages"])
                except Exception as e:  # noqa: BLE001 — 검색어 하나 실패는 건너뜀
                    errs.append(f"{type(e).__name__}: {e}"[:160])
                    isinstance(e, SiteDown) or log(f"  {SITE_KO[name]} '{q}' 실패: {errs[-1]}")
                    continue
                for p in got:
                    if p["sid"] not in ids:
                        ids.add(p["sid"])
                        rows.append(p)
                time.sleep(net.delay)
            # 꼭 봐야 하는 회사 — 이름으로 찾는다(검색어·'신입' 조건 검색에는 요구 경력 1~2년 공고가 안 나온다)
            for q in (cfg.get("watch_companies") or []) if name in ("saramin", "jobkorea") else []:
                try:
                    got = mod.search(ctx, q, 1, any_career=True)
                except Exception as e:  # noqa: BLE001
                    errs.append(f"{type(e).__name__}: {e}"[:160])
                    isinstance(e, SiteDown) or log(f"  {SITE_KO[name]} 회사 '{q}' 실패: {errs[-1]}")
                    continue
                for p in got:
                    if q in p.get("company", "") and p["sid"] not in ids:
                        ids.add(p["sid"])
                        rows.append(p)
                time.sleep(net.delay)
            # 기업형태 필터 목록(검색어 없이): 대기업·공공·연구소·금융 공채 찾기 + 회사 기업형태 기록(기업 규모 필터)
            oc = cfg.get("open_call") or {}
            for code, kind in ((oc.get("lists") or {}).get(name, {}).items() if oc.get("enabled") and getattr(mod, "TYPED", False) else []):
                try:
                    got = mod.search(ctx, "", cfg["pages"], ctype=code)
                except Exception as e:  # noqa: BLE001
                    errs.append(f"{type(e).__name__}: {e}"[:160])
                    isinstance(e, SiteDown) or log(f"  {SITE_KO[name]} 기업형태 {code} 실패: {errs[-1]}")
                    continue
                store.learn_types(c, got, kind, name, now)
                for p in got:
                    if p["sid"] not in ids:
                        ids.add(p["sid"])
                        rows.append(p)
                time.sleep(net.delay)
            if hasattr(mod, "kinds"):   # 회사 채용 사이트: 사용자가 고른 회사의 종류(은행·금융/대기업)를 기록 — 기업 규모 필터·공채 확인
                kinds = mod.kinds(cfg)
                for key, kind in kinds.items():
                    store.learn_types(c, [p for p in rows if p["sid"].rsplit("-", 1)[0] == key], kind, name, now)
            filters.LEARNED = store.load_types(c)
            c.executemany("insert or ignore into seen values(?,?,?)", [(p["source"], p["sid"], now) for p in rows])
            kept = [p for p in rows if passes(p, cfg)]
            new = store.save_postings(c, kept, now)
            # 검색어가 모두 실패해 하나도 못 읽었으면 그 사이트 회차를 실패로 남긴다(화면의 '마지막 수집'에 이유가 보이게)
            err = f"모든 검색어 실패({len(errs)}개) — {errs[0]}" if errs and not rows else ""
            part = getattr(ctx, "site_errors", None) if name == COMPANY else None
            if part and not err:   # 회사 채용 사이트 몇 곳만 실패 — 나머지는 저장하되 어느 회사인지 남긴다
                err = "일부 회사 실패 — " + " / ".join(part)
                log(f"  {SITE_KO[name]} {err}")
            c.execute("insert into runs values(?,?,?,?,?,?)", (now, name, len(rows), len(kept), new, err[:300]))
            summary.append((name, len(rows), len(kept), new))
            log(f"{SITE_KO[name]}: 읽음 {len(rows)} · 조건 통과 {len(kept)} · 새 공고 {new}")
        except Exception as e:  # noqa: BLE001 — 한 사이트가 막혀도 나머지는 계속
            c.execute("insert into runs values(?,?,?,?,?,?)", (now, name, 0, 0, 0, f"{type(e).__name__}: {e}"[:300]))
            log(f"{SITE_KO[name]}: 실패 {type(e).__name__}: {e}")
        c.commit()
    return summary


def _look(cfg, source, todo, control, budget, keep=live.is_open):
    """한 사이트의 공고 화면을 차례로 확인 → ([(sid, 열림 1·닫힘 0·모름 None, 이유)], 사이트 전체 문제).
    먼저 방금 목록에서 본 공고로 판정이 맞는지 점검한다 — 화면 형식이 바뀌어 열린 공고까지 '마감'으로 읽으면 아무것도 내리지 않는다."""
    net, t0, out = Net(cfg), time.time(), []
    ask = lambda sid: keep(net, cfg, source, sid)  # noqa: E731
    err = "점검할 열린 공고가 없음"
    for sid in control:
        try:
            if ask(sid):
                err = ""
                break
            err = "방금 목록에 있던 공고도 마감으로 읽힘"
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"[:160]
        time.sleep(net.delay)
    if err:
        return [], err
    for sid in todo:
        if time.time() - t0 > budget:
            break
        time.sleep(net.delay)
        try:
            out.append((sid, int(ask(sid)), ""))
        except SiteDown:   # 접속하지 않은 공고는 확인한 것으로 치지 않는다 — 다음 회차에
            break
        except Exception as e:  # noqa: BLE001 — 못 읽은 공고는 그대로 둔다
            out.append((sid, None, f"{type(e).__name__}: {e}"[:160]))
    return out, ""


def recheck(c, cfg, budget=300, after_h=24, log=print, look=_look):
    """조기 마감 확인 — 최근 목록에서 안 보이는 공고의 화면을 열어 접수가 끝난 것을 표시한다(view.items가 뺀다). 사이트마다 동시에, 같은 사이트는 천천히.
    닫힌 공고가 목록에 다시 보이면 다시 확인해 열렸을 때만 되살린다. → {사이트: (확인, 닫힘, 못 읽음, 문제)}"""
    now = datetime.now()
    day, old = now.strftime("%Y-%m-%d"), (now - timedelta(hours=after_h)).isoformat(timespec="seconds")
    since = (now - timedelta(days=cfg["conditions"]["open_days"])).isoformat(timespec="seconds")
    rows = c.execute("""select p.source, p.sid, p.last_seen, l.at, l.open from postings p left join live l on l.source = p.source and l.sid = p.sid
                        where coalesce(p.cats,'') != ? and ((p.deadline glob '20[0-9][0-9]-*' and p.deadline >= ?) or (p.deadline not glob '20[0-9][0-9]-*' and p.first_seen >= ?))
                        order by l.at is not null, l.at, p.last_seen""", (opencall.EXCLUDED, day, since)).fetchall()
    todo, control = {}, {}
    for source, sid, seen, at, is_open in rows:
        if not cfg["sources"].get(source):
            continue
        if is_open == 0:
            if seen > at:   # 닫힌 뒤 목록에 다시 나타남
                todo.setdefault(source, []).append(sid)
        elif seen < old:
            if at is None or at < old:
                todo.setdefault(source, []).append(sid)
        else:
            control.setdefault(source, []).append((seen, sid))
    out = {}
    with ThreadPoolExecutor(max(1, len(todo))) as pool:
        jobs = {s: pool.submit(look, cfg, s, sids, [i for _, i in sorted(control.get(s, []), reverse=True)[:3]], budget) for s, sids in todo.items()}
        for s, f in jobs.items():
            got, err = f.result()
            at = datetime.now().isoformat(timespec="seconds")
            for sid, is_open, why in got:   # 못 읽은 것은 앞 판정을 지킨다
                c.execute("insert into live values(?,?,?,?,?) on conflict(source, sid) do update set at=excluded.at, error=excluded.error, open=coalesce(excluded.open, open)", (s, sid, at, is_open, why))
            c.commit()
            shut, bad = sum(o == 0 for _, o, _ in got), sum(o is None for _, o, _ in got)
            out[s] = (len(got), shut, bad, err)
            log(f"조기 마감 확인 {SITE_KO[s]}: " + (f"건너뜀 — {err}" if err else f"확인 {len(got)} · 내림 {shut} · 못 읽음 {bad} · 남음 {len(todo[s]) - len(got)}"))
    return out


def reverify(c, cfg):
    """저장된 상세 글로 경력·학력 판정을 지금 규칙·설정으로 다시 → 바뀐 건수."""
    n = 0
    for source, sid, body, text, cv0, ev0, note0, career, edu in c.execute(
            "select d.source, d.sid, d.body, d.ocr, d.career_v, d.edu_v, d.note, p.career, p.edu "
            "from details d join postings p using(source, sid) where d.error = ''").fetchall():
        cv, ev, note = verify.verify((body or "") + "\n" + (text or ""), career, edu, site_conditions(cfg, source, sid))
        if (cv, ev, note) != (cv0, ev0, note0):
            c.execute("update details set career_v=?, edu_v=?, note=? where source=? and sid=?", (cv, ev, note, source, sid))
            n += 1
    c.commit()
    return n


class _Lock:
    """상세 확인은 한 번에 하나만(정기 수집과 수동 실행이 같은 이미지를 동시에 읽지 않게)."""

    def __init__(self, path):
        self.f = open(path, "w")

    def acquire(self):
        try:
            import fcntl
        except ImportError:   # Windows — 잠금 없이 진행
            return True
        try:
            fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


def enrich(c, cfg, lock_path, budget=None, limit=400, log=print):
    """상세 확인 안 한 공고(제목 감점·즉시 제외 공고는 빼고) 최신 순으로 → details 표. 실패한 것은 retry_failed_after_h 뒤 다시."""
    dcfg = cfg["detail"]
    if not dcfg["enabled"]:
        return 0
    filters.LEARNED = store.load_types(c)
    lock = _Lock(lock_path)
    if not lock.acquire():
        log("상세 확인: 다른 회차가 진행 중이라 이번엔 건너뜀")
        return 0
    changed = reverify(c, cfg)
    if changed:
        log(f"경력·학력 판정 다시 계산: {changed}건 바뀜")
    budget = budget or dcfg["budget_sec"]
    rows = c.execute(f"""select p.source, p.sid, p.url, p.title, p.career, p.edu, p.company, p.location from postings p left join details d on d.source = p.source and d.sid = p.sid
                        where d.sid is null or (d.error != '' and d.fetched_at < datetime('now', 'localtime', '-{int(dcfg["retry_failed_after_h"])} hours'))
                        order by p.first_seen desc""").fetchall()
    rows = [r for r in rows if score.score(r[3], "", cfg, False)["stage"] == "pending"][:limit]   # 제목 감점·즉시 제외는 상세를 보지 않음
    net = Net(cfg)
    ctx = Ctx(cfg, net)
    # 같은 이미지(여러 사이트에 함께 올린 공고·다시 올린 공고)는 글자를 다시 읽지 않는다 — 본문은 사이트마다 받는다
    # (사이트마다 문구가 달라 요구조건을 잡을 기회가 늘어난다 — 11-28 실측: 같은 공고 22묶음 중 5묶음 판정이 사이트마다 달랐음)
    cache = store.OcrCache(c) if cfg.get("dedup", {}).get("enabled", True) else None
    t0, done, imgs = time.time(), 0, 0
    for source, sid, url, title, career, edu, company, location in rows:
        if time.time() - t0 > budget:
            break
        now = datetime.now().isoformat(timespec="seconds")
        try:
            body, urls, edu_hint = SOURCES[source].detail(ctx, sid)
            with tempfile.TemporaryDirectory() as td:
                text, n = ocr.read_images(urls, url, Path(td), net, dcfg, site=source, log=log, cache=cache)
            cv, ev, note = verify.verify(body + "\n" + text, career, edu_hint or edu, site_conditions(cfg, source, sid))
            c.execute("insert or replace into details values(?,?,?,?,?,?,?,?,?,?)", (source, sid, now, body[:60000], text[:60000], n, cv, ev, note, ""))
            cur = c.execute("select cats from postings where source=? and sid=?", (source, sid)).fetchone()[0]
            if cur == opencall.OPEN:
                c.execute("update postings set cats=? where source=? and sid=?",
                          (",".join(opencall.resolve(title, company, body + "\n" + text, cfg)), source, sid))
            elif cur and cur != opencall.EXCLUDED and opencall.office_duty(body + "\n" + text):
                # 제목은 IT 직무 표현이지만 본문 업무가 사무·경영지원뿐(12-20 SK쉴더스 '출입시스템 관리자' = 사원증 발급·구매·회계·응대)
                c.execute("update postings set cats=? where source=? and sid=?", (opencall.EXCLUDED, source, sid))
            done, imgs = done + 1, imgs + n
        except SiteDown:   # 접속하지 않은 공고는 실패로 남기지 않는다 — 다음 회차에
            continue
        except Exception as e:  # noqa: BLE001
            c.execute("insert or replace into details values(?,?,?,?,?,?,?,?,?,?)", (source, sid, now, "", "", 0, "", "", "", f"{type(e).__name__}: {e}"[:300]))
        c.commit()
        time.sleep(min(2, net.delay))
    hit = f" · 같은 이미지 글자 재사용 {cache.hits}장" if cache and cache.hits else ""
    log(f"상세 확인: {done}건(이미지 {imgs}장 글자 읽음{hit}) · 남은 {max(0, len(rows) - done)}건 · {int(time.time() - t0)}초")
    return done
