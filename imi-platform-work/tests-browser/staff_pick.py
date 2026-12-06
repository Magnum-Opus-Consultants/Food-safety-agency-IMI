"""Batch A part 2, PICKLIST: helpers for the walks that pick an FSA staff member on the phone's Raise screen (360 x 800). Invented data only."""
import json

from car_walk import labelled
from harness import check, django
from test_phone_page import no_sideways, tap, wait_text

# every box and button of the pick list: a visible label (checked by `labelled`) and a touch target of at least 44 x 44 px
TOO_SMALL = """() => { const out = []; document.querySelectorAll('[data-testid="nc-staff"] select, [data-testid="nc-staff"] input, [data-testid="rtype-fsa_staff"]')
  .forEach(el => { const b = el.getBoundingClientRect(); if (b.width === 0 && b.height === 0) return;
    if (b.height < 44 || b.width < 44) out.push((el.getAttribute('data-testid') || el.tagName) + ' ' + Math.round(b.width) + 'x' + Math.round(b.height)); });
  return out; }"""


def person_id(login):
    r = django("shell", "-c", f"from people.models import Person; print('PID=' + str(Person.objects.get(login_name='{login}').pk))")
    return next(x[4:] for x in r.stdout.split() if x.startswith("PID="))


def detail_of(desc):
    """The stored raise details of the CAR with this description: the linked person's login (or '-'), and the flags."""
    r = django("shell", "-c", "from ledger.models import NcDetail; d = NcDetail.objects.select_related('recipient_person', 'nc')"
               f".get(nc__description={json.dumps(desc)}); print('DET=' + (d.recipient_person.login_name if d.recipient_person else '-') + '|'"
               " + ','.join(d.flags) + '|' + d.recipient)")
    line = next(x for x in r.stdout.splitlines() if x.startswith("DET="))[4:]
    login, flags, typed = line.split("|", 2)
    return {"person": login, "flags": [f for f in flags.split(",") if f], "recipient": typed}


def pick_options(p):
    """The names offered on the pick list (the first line, 'Not on the list ...', left out)."""
    return p.eval_on_selector_all('[data-testid="nc-staff-pick"] option', "els => els.filter(e => e.value).map(e => e.textContent)")


def open_staff_raise(p, level, desc, imm=""):
    """The Raise screen filled up to the recipient, with the type 'FSA staff' chosen."""
    tap(p, "raise-nc-home")
    p.wait_for_selector('[data-testid="nc"]')
    tap(p, f"sev-{level}")
    tap(p, "area-Slaughter floor")
    tap(p, "cat-Other")
    p.fill('[data-testid="nc-desc"]', desc)
    if imm:
        p.fill('[data-testid="nc-imm"]', imm)
    tap(p, "rtype-fsa_staff")
    p.wait_for_selector('[data-testid="nc-staff"]')


def size_checks(p, where):
    labelled(p, where)
    small = p.evaluate(TOO_SMALL)
    check(f"{where}: every pick-list box and the 'FSA staff' button is at least 44 x 44 px", small == [], str(small))
    check(f"{where}: no sideways scroll on the phone", no_sideways(p))


def save_raise(p, due="", wait_sent=True):
    if due:
        p.fill('[data-testid="nc-due"]', due)
    tap(p, "nc-save")
    p.wait_for_selector('[data-testid="home"]')
    if wait_sent:
        wait_text(p, "waiting", "Nothing waiting")


def raise_staff_on_phone(p, level, desc, imm, name_option, due=""):
    """Raise a CAR against an FSA staff member PICKED from the list (name_option: the option's words, e.g. 'Inspector Test 2 (invented) (inspector)')."""
    open_staff_raise(p, level, desc, imm)
    p.select_option('[data-testid="nc-staff-pick"]', label=name_option)
    p.wait_for_selector('[data-testid="nc-staff-linked"]')
    size_checks(p, f"raise a {level} against FSA staff (person picked)")
    save_raise(p, due)


def idb_staff(p, age_days=None, delete=False):
    """Change the phone's stored pick list: make it `age_days` old, or delete it. Returns the stored list (JSON) or None."""
    return p.evaluate("""async ([age, del_]) => { const db = await new Promise((ok, no) => { const r = indexedDB.open('imi-phone', 1); r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error); });
      const c = await new Promise((ok) => { const r = db.transaction('kv').objectStore('kv').get('staffList'); r.onsuccess = () => ok(r.result || null); });
      const n = del_ ? null : (c && age !== null ? { ...c, kept_at: Date.now() - age * 86400000 } : c);
      await new Promise((ok) => { const t = db.transaction('kv', 'readwrite'); if (del_) t.objectStore('kv').delete('staffList'); else if (n) t.objectStore('kv').put(n, 'staffList'); t.oncomplete = () => ok(); });
      return n ? JSON.stringify(n) : null; }""", [age_days, delete])
