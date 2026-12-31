"""land.py: the country a household lives in. It decides the currency of the whole app, the words that sort payments, the rules of taxes and pensions, and where prices come from.
Chosen once, on the first screen. One household counts in one currency: every sum in the database is in it, and nothing is ever converted.
  code()     DE or IN          look()     everything land.json knows about it
  choose(x)  on the first start       public()   what the pages need"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths, store
KEPT = os.path.join(paths.DATA, "settings", "land.json")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "land.json"), encoding="utf-8") as f: ALL = json.load(f)


def code(): c = (store.load(KEPT, None) or {}).get("land"); return c if c in ALL else "DE"
def look(): return ALL[code()]
def name(): return look()["name"]


def choose(x):
    if x in ALL: os.makedirs(os.path.dirname(KEPT), exist_ok=True); store.save(KEPT, {"land": x})


def public(): return {"id": code(), **{k: v for k, v in look().items() if k not in ("words", "cats", "without", "forecast", "prices")}, "all": [[k, v["pick"], v["money"]] for k, v in ALL.items()]}
